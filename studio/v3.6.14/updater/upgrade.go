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

//go:embed payload/display.json
var payload embed.FS

// Changes contain only UTF-8 UI edits. Unchanged bytes stay on the user's
// computer. The exact preimage and postimage are both checked before staging.
type edit struct {
	Start int    `json:"start"`
	End   int    `json:"end"`
	Text  string `json:"text"`
}
type delta struct {
	Before string `json:"before"`
	After  string `json:"after"`
	Edits  []edit `json:"edits"`
}

func clean(b []byte) []byte {
	b = bytes.TrimPrefix(b, []byte{0xef, 0xbb, 0xbf})
	return bytes.ReplaceAll(b, []byte("\r\n"), []byte("\n"))
}
func digest(b []byte) string {
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:])
}
func apply(original []byte, patch delta) ([]byte, error) {
	var buf bytes.Buffer
	pos := 0
	for _, op := range patch.Edits {
		if op.Start < pos || op.End < op.Start || op.End > len(original) {
			return nil, fmt.Errorf("invalid display patch bounds")
		}
		buf.Write(original[pos:op.Start])
		buf.WriteString(op.Text)
		pos = op.End
	}
	buf.Write(original[pos:])
	if digest(buf.Bytes()) != patch.After {
		return nil, fmt.Errorf("updated display did not pass its integrity check")
	}
	return buf.Bytes(), nil
}

var updateNames = []string{"FastViewshed_GUI.py", "professional_ui.py"}

func install(root string) (string, error) {
	var trusted map[string]delta
	manifest, e := payload.ReadFile("payload/display.json")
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
		patch, ok := trusted[name]
		if !ok || len(patch.Edits) == 0 {
			return "", fmt.Errorf("missing display patch")
		}
		normalized := clean(previous)
		hash := digest(normalized)
		if hash == patch.After {
			continue
		}
		if hash != patch.Before {
			return "", fmt.Errorf("expected the original 3.6.13 UI file: %s (no files changed)", name)
		}
		replacement, err := apply(normalized, patch)
		if err != nil {
			return "", err
		}
		changed = append(changed, name)
		originals[name] = previous
		next[name] = replacement
	}
	if len(changed) == 0 {
		return "", nil
	}
	if len(changed) != len(updateNames) {
		return "", fmt.Errorf("mixed UI versions, restore both originals from the same backup first")
	}
	backup, e := os.MkdirTemp(root, "StudioBackup-3.6.13-")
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
