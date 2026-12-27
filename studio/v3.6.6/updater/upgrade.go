package main

import (
	"bytes"
	"crypto/sha256"
	"embed"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
)

//go:embed payload/FastViewshed_GUI.py payload/professional_ui.py payload/desktop_workflow.py payload/accepted.json
var payload embed.FS

func normalizedSHA(b []byte) string {
	b = bytes.TrimPrefix(b, []byte{0xef, 0xbb, 0xbf})
	b = bytes.ReplaceAll(b, []byte("\r\n"), []byte("\n"))
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:])
}

var updateNames = []string{"FastViewshed_GUI.py", "professional_ui.py", "desktop_workflow.py"}

func install(root string) (string, error) {
	var trusted map[string][]string
	manifest, e := payload.ReadFile("payload/accepted.json")
	if e != nil {
		return "", e
	}
	if e = json.Unmarshal(manifest, &trusted); e != nil {
		return "", e
	}
	root, e = filepath.Abs(root)
	if e != nil {
		return "", e
	}
	directory, e := os.Stat(root)
	if e != nil || !directory.IsDir() {
		return "", fmt.Errorf("program folder not found: %s", root)
	}
	for _, marker := range []string{"FastViewshed.exe", "Run_Fast_Viewshed.bat", "licensing.py"} {
		st, err := os.Lstat(filepath.Join(root, marker))
		if err != nil || !st.Mode().IsRegular() {
			return "", fmt.Errorf("not an installed or portable Fast Viewshed program folder: %s", root)
		}
	}
	lock := filepath.Join(root, ".studio-upgrade-lock")
	if e = os.Mkdir(lock, 0700); e != nil {
		return "", fmt.Errorf("cannot lock the program folder: %w", e)
	}
	defer os.RemoveAll(lock)
	changed := []string{}
	originals := map[string][]byte{}
	next := map[string][]byte{}
	for _, name := range updateNames {
		f := filepath.Join(root, name)
		st, err := os.Lstat(f)
		if err != nil || !st.Mode().IsRegular() || st.Size() > 2<<20 {
			return "", fmt.Errorf("missing or unexpected file: %s", name)
		}
		previous, err := os.ReadFile(f)
		if err != nil {
			return "", err
		}
		replacement, err := payload.ReadFile("payload/" + name)
		if err != nil {
			return "", err
		}
		checksum := normalizedSHA(previous)
		if checksum == normalizedSHA(replacement) {
			continue
		}
		allowed := false
		for _, hash := range trusted[name] {
			if checksum == hash {
				allowed = true
				break
			}
		}
		if !allowed {
			return "", fmt.Errorf("file is not a supported 3.6.4 or 3.6.5 version: %s (no files changed)", name)
		}
		changed = append(changed, name)
		originals[name] = previous
		next[name] = replacement
	}
	if len(changed) == 0 {
		return "", nil
	}
	backup, e := os.MkdirTemp(root, "StudioBackup-")
	if e != nil {
		return "", e
	}
	for _, name := range changed {
		if e = os.WriteFile(filepath.Join(backup, name), originals[name], 0600); e != nil {
			return backup, e
		}
		if e = os.WriteFile(filepath.Join(lock, name), next[name], 0600); e != nil {
			return backup, e
		}
	}
	for i, name := range changed {
		if e = os.Rename(filepath.Join(lock, name), filepath.Join(root, name)); e != nil {
			for _, restore := range changed[:i] {
				stage := filepath.Join(lock, restore+".restore")
				if re := os.WriteFile(stage, originals[restore], 0600); re != nil {
					return backup, fmt.Errorf("%v; rollback could not finish: %w", e, re)
				}
				if re := os.Rename(stage, filepath.Join(root, restore)); re != nil {
					return backup, fmt.Errorf("%v; rollback could not finish: %w", e, re)
				}
			}
			return backup, e
		}
	}
	return backup, nil
}
