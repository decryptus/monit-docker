package main

import (
	"net/http/httptest"
	"testing"
)

func TestStorageReadPolicy(t *testing.T) {
	for _, enabled := range []bool{false, true} {
		p := policy{storage: enabled}
		cases := []struct {
			method, path string
			allowed      bool
		}{
			{"GET", "/v1.45/system/df", enabled},
			{"GET", "/v1.45/system/df?type=volume", false},
			{"POST", "/v1.45/system/df", false},
			{"GET", "/v1.45/info", false},
			{"POST", "/v1.45/images/prune", false},
			{"POST", "/v1.45/volumes/prune", false},
			{"POST", "/v1.45/containers/prune", false},
			{"POST", "/v1.45/build/prune", false},
			{"DELETE", "/v1.45/volumes/example", false},
			{"GET", "/v1.45/system/%64f", false},
			{"GET", "/v1.45/system/df/", false},
		}
		for _, c := range cases {
			r := httptest.NewRequest(c.method, c.path, nil)
			if got := p.allowed(r); got != c.allowed {
				t.Errorf("storage=%v %s %s: got %v", enabled, c.method, c.path, got)
			}
		}
	}
}
