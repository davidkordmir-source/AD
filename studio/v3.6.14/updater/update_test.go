package main

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func TestUIUpdate(t *testing.T) {
	source := os.Getenv("STUDIO_3613_UI")
	expected := os.Getenv("STUDIO_3614_UI")
	if source == "" || expected == "" {
		t.Skip("set both UI source directories for offline update tests")
	}
	for _, scenario := range []string{"exact", "crlf", "unsupported", "busy", "missing", "mixed", "not-installed"} {
		t.Run(scenario, func(t *testing.T) {
			base := t.TempDir()
			put := func(name string, b []byte) {
				if err := os.WriteFile(filepath.Join(base, name), b, 0600); err != nil {
					t.Fatal(err)
				}
			}
			load := func(dir, name string) []byte {
				v, err := os.ReadFile(filepath.Join(dir, name))
				if err != nil {
					t.Fatal(err)
				}
				return v
			}
			for _, name := range []string{"FastViewshed.exe", "Run_Fast_Viewshed.bat", "licensing.py", "settings.json", "logo.png", "studio_splash.py", "desktop_workflow.py"} {
				if scenario == "not-installed" && name == "FastViewshed.exe" {
					continue
				}
				put(name, []byte("unchanged fixture"))
			}
			originals := map[string][]byte{}
			for i, name := range updateNames {
				raw := load(source, name)
				if scenario == "crlf" {
					raw = append([]byte{0xef, 0xbb, 0xbf}, bytes.ReplaceAll(raw, []byte("\n"), []byte("\r\n"))...)
				}
				if scenario == "unsupported" && i == 1 {
					raw = append(raw, '#')
				}
				if scenario == "mixed" && i == 0 {
					raw = load(expected, name)
				}
				if scenario == "missing" && i == 1 {
					continue
				}
				put(name, raw)
				originals[name] = raw
			}
			if scenario == "busy" {
				if err := os.Mkdir(filepath.Join(base, ".studio-upgrade-lock"), 0700); err != nil {
					t.Fatal(err)
				}
			}
			backup, err := install(base)
			if scenario == "exact" || scenario == "crlf" {
				if err != nil || backup == "" {
					t.Fatalf("update failed %v", err)
				}
				for _, name := range updateNames {
					if !bytes.Equal(load(expected, name), load(base, name)) || !bytes.Equal(load(backup, name), originals[name]) {
						t.Fatal(name)
					}
				}
				if p, err := install(base); err != nil || p != "" {
					t.Fatal("repeat update")
				}
				for _, name := range updateNames {
					put(name, load(backup, name))
				}
			} else if err == nil || backup != "" {
				t.Fatal("unexpected modification")
			}
			for name, data := range originals {
				if !bytes.Equal(load(base, name), data) {
					t.Fatal("original changed", name)
				}
			}
			for _, name := range []string{"licensing.py", "settings.json", "logo.png", "studio_splash.py", "desktop_workflow.py"} {
				if string(load(base, name)) != "unchanged fixture" {
					t.Fatal("unexpected change", name)
				}
			}
		})
	}
}
func TestRejectBrokenManifest(t *testing.T) {
	b, e := payload.ReadFile("payload/display.json")
	if e != nil {
		t.Fatal(e)
	}
	var patches map[string]delta
	if e = json.Unmarshal(b, &patches); e != nil || len(patches) != 2 {
		t.Fatal("manifest")
	}
	for _, p := range patches {
		if len(p.Before) != 64 || len(p.After) != 64 || len(p.Edits) == 0 {
			t.Fatal("metadata")
		}
		if _, err := apply([]byte("bad"), p); err == nil {
			t.Fatal("unsafe offsets")
		}
	}
}
