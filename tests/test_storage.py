"""Storage accounting, bounded collection, interface parity and failure isolation."""
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from monit_docker.adapters.storage import (StorageCollector, StorageFailure, collect_storage,
                                           filesystem_usage, read_usage)
from monit_docker.core.storage import docker_usage
from monit_docker.domain.storage import empty_sample, storage_options
from monit_docker.storage import StorageService
from monit_docker.service import MonitorService
from monit_docker.domain.rules import CycleResult
from monit_docker.outputs.prometheus import render_metrics
from monit_docker.mobile_notifications import observation_episode


def usage():
    return dict(LayersSize=150,
                Images=[dict(Id='i1', Size=100, SharedSize=50, Containers=1),
                        dict(Id='i2', Size=100, SharedSize=50, Containers=0)],
                Containers=[dict(Id='a'*64, SizeRw=10, SizeRootFs=110, State='running', Created=1),
                            dict(Id='b'*64, SizeRw=20, SizeRootFs=120, State='exited', Created=2)],
                Volumes=[dict(Name='data', Driver='local', UsageData=dict(Size=40, RefCount=1)),
                         dict(Name='old', Driver='local', UsageData=dict(Size=60, RefCount=0))],
                BuildCache=[dict(ID='b1', Size=90, InUse=False, Shared=True),
                            dict(ID='b2', Size=30, InUse=False, Shared=False),
                            dict(ID='b3', Size=10, InUse=True, Shared=False)])


def sample(percent=90):
    result = empty_sample('ok')
    result['docker'] = docker_usage(usage())
    row = filesystem_usage('data', '/ignored', lambda _: SimpleNamespace(
        f_frsize=1, f_bsize=1, f_blocks=100, f_bfree=100-percent, f_bavail=100-percent,
        f_files=100, f_ffree=100, f_favail=100))
    result['filesystems'] = [row]
    return result


class StorageAccountingTests(unittest.TestCase):
    def test_shared_images_are_counted_once_and_rootfs_is_excluded(self):
        rows = docker_usage(usage())['categories']
        self.assertEqual(rows['images']['total_bytes'], 150)
        self.assertEqual(rows['images']['unique_unused_bytes'], 50)
        self.assertIsNone(rows['images']['reclaimable_bytes'])
        self.assertIsNone(rows['images']['active_bytes'])
        self.assertEqual(rows['containers']['total_bytes'], 30)
        self.assertEqual(rows['containers']['active_bytes'], 10)
        self.assertEqual(rows['containers']['unused_bytes'], 20)
        self.assertIsNone(rows['containers']['reclaimable_bytes'])
        self.assertEqual(rows['volumes']['reclaimable_bytes'], 60)
        self.assertEqual(rows['build_cache']['total_bytes'], 130)
        self.assertEqual(rows['build_cache']['shared_bytes'], 90)
        self.assertEqual(rows['build_cache']['reclaimable_bytes'], 30)

    def test_unknown_and_negative_values_do_not_become_zero(self):
        data = usage()
        data['Images'][0]['SharedSize'] = -1
        data['Containers'][0].pop('SizeRw')
        data['Volumes'][1]['UsageData']['Size'] = -1
        data['BuildCache'][0].pop('Shared')
        result = docker_usage(data)
        self.assertEqual(result['state'], 'partial')
        self.assertIsNone(result['categories']['images']['unique_active_bytes'])
        self.assertIsNone(result['categories']['containers']['total_bytes'])
        self.assertIsNone(result['categories']['volumes']['total_bytes'])
        self.assertIsNone(result['categories']['build_cache']['reclaimable_bytes'])
        self.assertIsNone(docker_usage({})['categories']['containers']['count'])
        self.assertEqual(docker_usage({'Containers': []})['categories']['containers']['total_bytes'], 0)

    def test_known_layer_total_survives_missing_image_details(self):
        image = docker_usage({'LayersSize': 0})['categories']['images']
        self.assertEqual(image['total_bytes'], 0)
        self.assertIsNone(image['count'])
        self.assertEqual(image['state'], 'partial')

    def test_unknown_volume_driver_is_explicit(self):
        for driver in ('nfs-plugin', 'unknown'):
            data = usage(); data['Volumes'][0]['Driver'] = driver
            row = docker_usage(data)['categories']['volumes']
            self.assertEqual(row['state'], 'partial')
            self.assertIsNone(row['total_bytes'])
        data['Volumes'][0]['UsageData']['RefCount'] = -1
        self.assertIsNone(docker_usage(data)['categories']['volumes']['unused_count'])

    def test_duplicate_identity_is_deduplicated_and_conflicts_are_rejected(self):
        data = usage(); data['Images'].append(copy.deepcopy(data['Images'][0]))
        self.assertEqual(docker_usage(data)['categories']['images']['count'], 2)
        data['Images'][-1]['Size'] += 1
        with self.assertRaisesRegex(ValueError, 'invalid_response'):
            docker_usage(data)

    def test_running_stopped_unknown_and_concurrent_disappearance(self):
        data = usage()
        for state in ('running', 'paused', 'restarting'):
            data['Containers'][0]['State'] = state
            self.assertEqual(docker_usage(data)['categories']['containers']['active_count'], 1)
        for state in ('exited', 'dead', 'created'):
            data['Containers'][0]['State'] = state
            self.assertEqual(docker_usage(data)['categories']['containers']['unused_count'], 2)
        data['Containers'][0]['State'] = 'future-state'
        self.assertIsNone(docker_usage(data)['categories']['containers']['active_count'])
        data['Containers'] = []
        self.assertEqual(docker_usage(data)['containers'], [])

    def test_record_limit_and_malformed_records(self):
        with self.assertRaisesRegex(ValueError, 'response_too_large'):
            docker_usage(usage(), 1)
        for bad in ([{}], ['bad'], [{'Id': 'x'*257}], [{'Id': 4}]):
            with self.assertRaises(ValueError):
                docker_usage({'Containers': bad})

    def test_reserved_blocks_full_filesystem_and_unsupported_inodes(self):
        stat = SimpleNamespace(f_frsize=4, f_bsize=4, f_blocks=100, f_bfree=20,
                               f_bavail=10, f_files=100, f_ffree=2, f_favail=2)
        row = filesystem_usage('data', '/', lambda _: stat)
        self.assertEqual(row['disk_total'], 400)
        self.assertEqual(row['disk_available'], 40)
        self.assertAlmostEqual(row['disk_percent'], 100*80/90)
        self.assertEqual(row['inode_percent'], 98)
        stat.f_bavail = 0; stat.f_files = 0
        row = filesystem_usage('data', '/', lambda _: stat)
        self.assertEqual(row['disk_percent'], 100)
        self.assertIsNone(row['inode_percent'])
        for failure, state in ((PermissionError(), 'permission_denied'), (FileNotFoundError(), 'unavailable')):
            self.assertEqual(filesystem_usage('data', '/', Mock(side_effect=failure))['state'], state)


class StorageConfigurationTests(unittest.TestCase):
    def test_offline_yaml_validates_and_preserves_storage(self):
        from monit_docker.adapters.validation import CheckedConfiguration, validate_configuration
        config = CheckedConfiguration('/not-present', 'storage:\n  enabled: true\n  filesystems:\n    data: /tmp\n').load()
        validate_configuration(config)
        self.assertTrue(config['storage']['enabled'])
        self.assertEqual(config['storage']['filesystems'], {'data': '/tmp'})

    def test_invalid_limits_and_paths_are_rejected_offline(self):
        from monit_docker.adapters.validation import validate_configuration, ConfigurationCheckError
        for options in ({'enabled':'true'}, {'docker':1}, {'interval':0}, {'timeout':31},
                        {'timeout':float('nan')}, {'max_records':True}, {'max_records':1.5},
                        {'max_response_bytes':9000000}, {'filesystems':[]}, {'filesystems':{'a':'relative'}},
                        {'filesystems':{'a\n':'/tmp'}}, {'filesystems':{'é':'/tmp'}},
                        {'filesystems':{'a':'/tmp\n'}}, {'filesystems':{'a'*65:'/tmp'}},
                        {'filesystems':{'a'+str(i):'/tmp' for i in range(17)}},
                        {'interval':900}, {'warning_percent':95}, {'unknown':True}):
            with self.subTest(options=options), self.assertRaises(ConfigurationCheckError):
                validate_configuration({'storage':options})

    def test_service_composition_disabled_by_default_and_no_docker_on_construction(self):
        from monit_docker.composition import build_storage
        self.assertIsNone(build_storage({}))
        with patch('subprocess.Popen', side_effect=AssertionError('unexpected collection')):
            self.assertIsInstance(build_storage({'storage':{'enabled':True}}), StorageService)


class StorageAdapterTests(unittest.TestCase):
    def test_only_read_endpoint_and_response_always_closed(self):
        response = Mock(status_code=200)
        response.iter_content.return_value = [json.dumps(usage()).encode()]
        api = Mock(); api._get.return_value = response; api._url.return_value = 'local/system/df'
        result = read_usage(api, storage_options())
        self.assertEqual(result['state'], 'ok')
        api._url.assert_called_once_with('/system/df')
        api._get.assert_called_once_with('local/system/df', stream=True, timeout=10)
        response.close.assert_called_once()
        self.assertEqual(set(call[0] for call in api.mock_calls), {'_url','_get','_get().iter_content','_get().close'})

    def test_denials_unsupported_and_oversized_body_are_explicit(self):
        for code, expected in ((403,'permission_denied'),(401,'permission_denied'),(404,'unsupported'),(501,'unsupported'),(500,'unavailable')):
            response=Mock(status_code=code); api=Mock(); api._get.return_value=response
            with self.assertRaisesRegex(StorageFailure, expected):
                read_usage(api, storage_options())
            response.close.assert_called_once()
        for chunks, expected in (([b'x'*4097], 'response_too_large'), ([b'invalid'], 'invalid_response')):
            response=Mock(status_code=200); response.iter_content.return_value=chunks
            api=Mock(); api._get.return_value=response
            with self.assertRaisesRegex(StorageFailure, expected):
                read_usage(api, storage_options({'max_response_bytes':4096}))
            response.close.assert_called_once()

    def test_record_limit_has_its_own_machine_readable_error(self):
        response=Mock(status_code=200);response.iter_content.return_value=[json.dumps(usage()).encode()]
        api=Mock();api._get.return_value=response
        with self.assertRaisesRegex(StorageFailure,'response_too_large'):
            read_usage(api,storage_options({'max_records':1}))

    def test_filesystem_failure_does_not_hide_docker_and_vice_versa(self):
        client=Mock(); response=Mock(status_code=403); client.api._get.return_value=response
        with patch('monit_docker.adapters.docker.client_factory', return_value=lambda:client):
            result=collect_storage({'storage':{'enabled':True,'filesystems':{'scratch':'/tmp'}}})
        self.assertEqual(result['state'],'partial')
        self.assertEqual(result['filesystems'][0]['state'],'ok')
        self.assertEqual(result['docker']['state'],'permission_denied')
        client.close.assert_called_once()

    def test_process_timeout_is_killed_reaped_and_never_duplicated(self):
        collector=StorageCollector({'storage':{'enabled':True}})
        process=Mock(); process.poll.return_value=None
        process.communicate.side_effect=subprocess.TimeoutExpired('worker',10)
        process.wait.side_effect=subprocess.TimeoutExpired('worker',1)
        with patch('subprocess.Popen', return_value=process) as popen:
            self.assertEqual(collector.collect()['state'],'timeout')
            self.assertEqual(collector.collect()['state'],'timeout')
            popen.assert_called_once()
            process.kill.assert_called_once()
            process.poll.return_value=-9; process.wait.side_effect=None
            collector.close()
            self.assertIsNone(collector._process)
            process.stdout.close.assert_called_once()

    def test_real_disposable_filesystem_worker_and_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            config={'storage':{'enabled':True,'docker':False,'filesystems':{'scratch':directory}}}
            collector=StorageCollector(config)
            result=collector.collect()
            self.assertEqual(result['state'],'ok')
            self.assertGreater(result['filesystems'][0]['disk_total'],0)
            self.assertEqual(os.listdir(directory), [])
            path=Path(directory)/'config.yml'
            import yaml
            path.write_text(yaml.safe_dump(config))
            command=[sys.executable,'-m','monit_docker','-c',str(path),'storage']
            run=subprocess.run(command,capture_output=True,text=True,timeout=15)
            self.assertEqual(run.returncode,0,run.stderr)
            value=json.loads(run.stdout)
            self.assertEqual(value['docker']['state'],'disabled')
            self.assertEqual(value['filesystems'][0]['name'],'scratch')
            self.assertIsNone(collector._process)

    def test_worker_deadline_against_slow_header_server(self):
        import socketserver
        class Slow(socketserver.BaseRequestHandler):
            def handle(self):
                stop.wait(3)
        stop=threading.Event()
        server=socketserver.ThreadingTCPServer(('127.0.0.1',0),Slow)
        server.daemon_threads=True
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            config={'storage':{'enabled':True,'timeout':1},'clients':{'test':{'config':{'base_url':'tcp://127.0.0.1:%s'%server.server_address[1],'version':'1.45'}}}}
            collector=StorageCollector(config)
            started=time.monotonic();result=collector.collect()
            self.assertEqual(result['state'],'timeout')
            self.assertLess(time.monotonic()-started,2.5)
            self.assertIsNone(collector._process)
        finally:
            stop.set();server.shutdown();server.server_close();thread.join()


class StorageServiceTests(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.collector=Mock();self.collector.collect.side_effect=lambda:sample()
        self.storage=StorageService(self.collector,{'enabled':True},clock=lambda:self.now,monotonic=lambda:self.now)

    def test_deduplication_recovery_staleness_and_growth(self):
        self.storage.refresh();self.storage.refresh()
        self.assertEqual(self.storage.status()['episodes_total'],1)
        self.now+=300
        result=sample();result['docker']['categories']['images']['total_bytes']+=50
        self.collector.collect.side_effect=lambda:copy.deepcopy(result)
        self.storage.refresh()
        self.assertEqual(self.storage.status()['trends']['images']['delta_bytes'],50)
        self.now+=901
        value=self.storage.status()
        self.assertEqual(value['state'],'stale');self.assertEqual(value['alerts'],[])
        self.collector.collect.side_effect=lambda:sample(20);self.storage.refresh()
        self.collector.collect.side_effect=lambda:sample(96);self.storage.refresh()
        self.assertEqual(self.storage.status()['episodes_total'],2)
        self.assertEqual(self.storage.status()['alerts'][0]['severity'],'critical')

    def test_unknown_collection_is_not_recovery(self):
        self.storage.refresh()
        self.collector.collect.side_effect=RuntimeError('sensitive credentials')
        self.storage.refresh()
        self.assertEqual(self.storage.status()['state'],'unavailable')
        self.assertNotIn('sensitive',json.dumps(self.storage.status()))
        self.collector.collect.side_effect=lambda:sample();self.storage.refresh()
        self.assertEqual(self.storage.status()['episodes_total'],1)

    def test_status_reads_never_collect_and_are_isolated(self):
        self.storage.refresh()
        value=self.storage.status();value['filesystems'].clear()
        self.assertEqual(len(self.storage.status()['filesystems']),1)
        self.collector.collect.assert_called_once()

    def test_monitoring_continues_while_storage_collector_is_blocked(self):
        entered,release,stop=threading.Event(),threading.Event(),threading.Event()
        def collect():
            entered.set();release.wait(3);return sample()
        self.collector.collect.side_effect=collect
        monitor=MonitorService(lambda _:CycleResult((),()),interval=.01,storage=self.storage)
        thread=threading.Thread(target=monitor.run,args=(stop,));thread.start()
        try:
            self.assertTrue(entered.wait(1))
            deadline=time.monotonic()+1
            while monitor.status()['cycles_total']<3 and time.monotonic()<deadline:
                time.sleep(.01)
            self.assertGreaterEqual(monitor.status()['cycles_total'],3)
            self.assertEqual(monitor.status()['storage']['state'],'pending')
        finally:
            release.set();stop.set();thread.join(2)
        self.assertFalse(thread.is_alive())
        self.collector.close.assert_called_once()

    def test_metrics_and_mobile_episodes_preserve_unknowns_and_freshness(self):
        self.storage.refresh()
        monitor=MonitorService(lambda _:CycleResult((),()),storage=self.storage)
        monitor.run_cycle();status=monitor.status();metrics=render_metrics(status)
        self.assertIn('monit_docker_storage_docker_total_bytes{category="images"} 150',metrics)
        self.assertNotIn('monit_docker_storage_docker_reclaimable_bytes{category="images"}',metrics)
        self.assertNotIn('a'*64,metrics)
        first=observation_episode(status)
        status['storage']['alerts'][0]['value']=94
        self.assertEqual(first,observation_episode(status))
        self.now+=901;status=monitor.status()
        self.assertNotIn('monit_docker_storage_docker_total_bytes',render_metrics(status))
        self.assertIsNone(observation_episode(status))

    def test_host_cpu_uses_two_samples_and_counter_reset_is_unknown(self):
        result=sample(20);result['host'].update(state='ok',cpu_times=[100,50])
        self.collector.collect.side_effect=lambda:copy.deepcopy(result)
        self.storage.refresh();self.assertIsNone(self.storage.status()['host']['cpu_percent'])
        result['host']['cpu_times']=[200,60];self.storage.refresh()
        self.assertEqual(self.storage.status()['host']['cpu_percent'],90)
        result['host']['cpu_times']=[50,40];self.storage.refresh()
        self.assertIsNone(self.storage.status()['host']['cpu_percent'])
        self.assertNotIn('cpu_times',self.storage.status()['host'])

    def test_core_and_application_can_run_without_interfaces_or_docker(self):
        program='''
import importlib.abc, sys
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(('monit_docker.cli','monit_docker.adapters','docker','httpdis','curses','rich','textual')):
            raise AssertionError(fullname)
sys.meta_path.insert(0,Block())
from monit_docker.storage import StorageService
from monit_docker.domain.storage import empty_sample
class Collector:
    def collect(self): return empty_sample('ok')
service=StorageService(Collector(),{'enabled':True})
service.refresh()
assert service.status()['state']=='ok'
'''
        result=subprocess.run([sys.executable,'-c',program],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)

class StorageHttpTests(unittest.TestCase):
    def test_authenticated_status_metrics_and_forbidden_mutation_share_cache(self):
        import http.client
        from monit_docker.adapters.http import StatusServer
        from monit_docker.adapters.http_security import HttpSecurity
        collector=Mock();collector.collect.return_value=sample()
        storage=StorageService(collector,{'enabled':True});storage.refresh()
        monitor=MonitorService(lambda _:CycleResult((),()),storage=storage);monitor.run_cycle()
        token='storage-test-token-0123456789abcdef'
        server=StatusServer(('127.0.0.1',0),monitor,HttpSecurity(status_token=token,metrics_token=token))
        thread=threading.Thread(target=server.serve_forever);thread.start()
        def request(path,method='GET',authorized=True):
            connection=http.client.HTTPConnection(*server.server_address,timeout=3)
            try:
                connection.request(method,path,headers={'Authorization':'Bearer '+token} if authorized else {})
                response=connection.getresponse();return response.status,response.read()
            finally:
                connection.close()
        try:
            self.assertEqual(request('/v1/status',authorized=False)[0],403)
            code,body=request('/v1/status');self.assertEqual(code,200)
            self.assertEqual(json.loads(body)['storage']['docker'],storage.status()['docker'])
            code,body=request('/metrics');self.assertEqual(code,200)
            self.assertIn(b'monit_docker_storage_docker_total_bytes',body)
            self.assertEqual(request('/v1/status','POST')[0],405)
            collector.collect.assert_called_once()
        finally:
            server.shutdown();thread.join(3);server.server_close()
        self.assertFalse(thread.is_alive())

    def test_partial_docker_failure_allows_filesystem_alert_recovery(self):
        result=sample();result['state']='partial';result['docker']['state']='permission_denied'
        collector=Mock();collector.collect.side_effect=lambda:copy.deepcopy(result)
        service=StorageService(collector,{'enabled':True});service.refresh()
        result['filesystems'][0]['disk_percent']=1;service.refresh()
        result['filesystems'][0]['disk_percent']=90;service.refresh()
        self.assertEqual(service.status()['episodes_total'],2)

    def test_metric_metadata_is_declared_once_for_multiple_filesystems(self):
        result=sample();second=copy.deepcopy(result['filesystems'][0]);second['name']='other'
        result['filesystems'].append(second)
        collector=Mock();collector.collect.return_value=result
        service=StorageService(collector,{'enabled':True});service.refresh()
        monitor=MonitorService(lambda _:CycleResult((),()),storage=service);monitor.run_cycle()
        metrics=render_metrics(monitor.status())
        declarations=[line for line in metrics.splitlines() if line.startswith('# TYPE')]
        self.assertEqual(len(declarations),len(set(declarations)))


class StorageNotificationTests(unittest.TestCase):
    def test_missing_storage_measurements_do_not_clear_mobile_episode(self):
        from monit_docker.mobile_notifications import MobileNotifications
        devices=Mock();devices.pending.return_value=[('principal','key',{'episode':'previous','next_attempt':0})]
        sender=Mock()
        snapshot={'ready':True,'containers':[],'storage':{'enabled':True,'state':'partial','alerts':[]}}
        delivery=MobileNotifications(devices,sender,lambda:snapshot,'https://localhost')
        delivery.cycle()
        devices.update.assert_not_called();sender.send.assert_not_called()
        snapshot['storage']['state']='ok'
        delivery.cycle()
        devices.update.assert_called_once_with('principal','key',{'episode':'previous','next_attempt':0},episode=None)
