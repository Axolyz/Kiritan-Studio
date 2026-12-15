package main

import (
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/x/ansi"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func loadTest(t *testing.T) *model {
	t.Helper()
	dir := filepath.Join(t.TempDir(), "中文 空格 きりたん")
	must := func(err error) {
		if err != nil {
			t.Fatal(err)
		}
	}
	must(os.MkdirAll(filepath.Join(dir, "presets"), 0755))
	for _, name := range []string{"Standard", "CV", "Basic"} {
		raw, e := os.ReadFile("../presets/" + name + ".txt")
		must(e)
		must(os.WriteFile(filepath.Join(dir, "presets", name+".txt"), raw, 0644))
		if name == "Standard" {
			must(os.WriteFile(filepath.Join(dir, "weights.txt"), []byte("\ufeff# local\r\n"+strings.ReplaceAll(string(raw), "\n", "\r\n")), 0644))
		}
	}
	s, e := readStore(dir)
	must(e)
	return initModel(s)
}
func press(m *model, k tea.KeyType) { m.Update(tea.KeyMsg{Type: k}) }
func typeIn(m *model, text string) {
	for _, r := range text {
		m.Update(tea.KeyMsg{Type: tea.KeyRunes, Runes: []rune{r}})
	}
}
func TestEdit(t *testing.T) {
	m := loadTest(t)
	if m.base.name != "Standard" || m.pending() {
		t.Fatal("semantic equality")
	}
	press(m, tea.KeyDown)
	press(m, tea.KeyLeft)
	if !m.pending() || m.cur[1] != 95 {
		t.Fatal("step")
	}
	press(m, tea.KeyEnter)
	typeIn(m, "120")
	press(m, tea.KeyEnter)
	if m.cur[1] != 95 || !strings.HasPrefix(m.msg, "!") {
		t.Fatal("validation")
	}
	typeIn(m, "3")
	press(m, tea.KeyDown)
	press(m, tea.KeyEnter)
	typeIn(m, "n")
	if m.cur[1] != 95 {
		t.Fatal("cancel")
	}
	press(m, tea.KeyEnter)
	typeIn(m, "y")
	if m.cur[1] != 0 || !m.pending() {
		t.Fatal("CV")
	}
	typeIn(m, "s")
	if m.pending() {
		t.Fatal(m.msg)
	}
	s, e := readStore(m.s.dir)
	if e != nil || s.disk.values != s.list[1].values || !strings.HasPrefix(string(s.disk.raw), "\ufeff# local\r\n") {
		t.Fatal(e)
	}
	backups, _ := os.ReadDir(filepath.Join(s.folder, "backups"))
	if len(backups) != 1 {
		t.Fatal("backup")
	}
	typeIn(m, "2")
	press(m, tea.KeyEnd)
	press(m, tea.KeyRight)
	typeIn(m, "q")
	if !m.question() {
		t.Fatal("quit protection")
	}
	typeIn(m, "n")
	typeIn(m, "u")
	if m.pending() {
		t.Fatal("undo")
	}
}
func TestPresets(t *testing.T) {
	m := loadTest(t)
	for _, s := range []string{"", "cv", "Standard", "../x", "A/B", "NUL", "COM1", "a:", "."} {
		if m.saveUser(s) == nil {
			t.Fatal(s)
		}
	}
	typeIn(m, "3d")
	if m.ask != "" {
		t.Fatal("modified builtin")
	}
	typeIn(m, "1")
	press(m, tea.KeyLeft)
	typeIn(m, "n日语测试")
	press(m, tea.KeyEnter)
	if len(m.s.list) != 4 || !m.pending() {
		t.Fatal("save as")
	}
	typeIn(m, "e一")
	press(m, tea.KeyEnter)
	typeIn(m, "u")
	typeIn(m, "i一")
	press(m, tea.KeyEnter)
	if m.cur[0] != 1.4 {
		t.Fatal("import", m.msg)
	}
	typeIn(m, "3")
	press(m, tea.KeyEnd)
	typeIn(m, "oy")
	typeIn(m, "dy")
	if len(m.s.list) != 3 {
		t.Fatal("delete")
	}
	if e := os.WriteFile(m.s.active, []byte("# external"), 0600); e != nil {
		t.Fatal(e)
	}
	if m.apply() == nil {
		t.Fatal("overwrote external changes")
	}
}
func TestSchema(t *testing.T) {
	m := loadTest(t)
	for _, bad := range []string{"strength = 5", "unknown = 4", "bad line"} {
		if _, err := parse(append(m.base.raw, []byte("\n"+bad)...)); err == nil {
			t.Fatal(bad)
		}
	}
	for _, i := range []int{0, 1, 3, 4, 7, 10, 15, 21} {
		for _, bad := range []string{"-101", "NaN", "Inf", "0x1p1", "abc"} {
			if _, e := fields[i].parse(bad); e == nil {
				t.Fatal(bad)
			}
		}
	}
	if _, e := fields[3].parse("2.5"); e == nil {
		t.Fatal("fractional choice")
	}
	for i := range fields {
		m.adjust(i, -1)
		m.adjust(i, 1)
		v, e := parse(format(m.base.raw, m.cur))
		if e != nil || v != m.cur {
			t.Fatal(i, e)
		}
	}
}
func TestLayout(t *testing.T) {
	m := loadTest(t)
	for _, sz := range [][2]int{{80, 24}, {44, 15}, {100, 40}} {
		m.width, m.height = sz[0], sz[1]
		for page := 0; page < 4; page++ {
			m.tab = page
			for r := 0; r < 24; r++ {
				m.sub = r
				lines := strings.Split(m.View(), "\n")
				if len(lines) > m.height {
					t.Fatal("tall", len(lines), page)
				}
				for _, line := range lines {
					if ansi.StringWidth(line) > m.width {
						t.Fatal(line)
					}
				}
			}
		}
	}
}
