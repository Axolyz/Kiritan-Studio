package main

import (
	"errors"
	"flag"
	"fmt"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"unicode"

	tea "github.com/charmbracelet/bubbletea"
)

type model struct {
	s                                 store
	base                              profile
	cur                               config
	tab, row, sub, sel, width, height int
	ask, input, msg                   string
	quit                              bool
}

func initModel(s store) *model {
	m := &model{s: s, cur: s.disk.values, width: 80, height: 24, base: s.disk}
	m.base.name = "自定义"
	for i, p := range s.list {
		if p.values == m.cur {
			m.base = p
			m.sel = i
			break
		}
	}
	return m
}
func (m *model) Init() tea.Cmd { return nil }
func (m *model) index() int {
	if m.tab == 1 {
		return m.sub
	}
	return m.row
}
func (m *model) pending() bool  { return m.cur != m.s.disk.values }
func (m *model) begin(a string) { m.ask = a; m.input = "" }
func (m *model) apply() error {
	if !m.pending() {
		m.msg = "当前参数已生效"
		return nil
	}
	data := format(m.s.disk.raw, m.cur)
	v, err := parse(data)
	if err != nil || v != m.cur {
		return errors.New("无法安全更新原文件")
	}
	if e := m.s.change(m.s.disk, data, false); e != nil {
		return e
	}
	m.s.disk.values = m.cur
	m.s.disk.raw = data
	m.msg = "已备份并应用。请重新打开 OpenUtau 工程"
	return nil
}
func (m *model) saveUser(name string) error {
	name = strings.TrimSpace(name)
	if !safeName(name) {
		return errors.New("请用 1–45 个字符命名，避开系统保留名、内置名与路径符号")
	}
	for _, p := range m.s.list {
		if strings.EqualFold(p.name, name) {
			return errors.New("名称已存在，可选中用户预设后按 O 覆盖")
		}
	}
	path := filepath.Join(m.s.folder, "user", name+".txt")
	if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
		return err
	}
	data := format(m.s.list[0].raw, m.cur)
	if e := create(path, data); e != nil {
		return e
	}
	m.base = profile{name, path, m.cur, data, false}
	m.s.list = append(m.s.list, m.base)
	m.sel = len(m.s.list) - 1
	m.msg = "已另存 " + name + "，按 S 应用到声库"
	return nil
}
func (m *model) choose(p profile) {
	m.cur = p.values
	m.base = p
	m.tab = 0
	m.row = 0
	m.msg = "已载入草稿，按 S 应用，U 撤销"
}
func (m *model) finish() error {
	q := m.ask
	v := strings.TrimSpace(m.input)
	m.ask = ""
	m.input = ""
	switch q {
	case "输入数值":
		i := m.index()
		x, err := fields[i].parse(v)
		if err != nil {
			return err
		}
		m.cur[i] = x
	case "另存名称":
		return m.saveUser(v)
	case "导入 TXT", "导出 TXT":
		v = strings.Trim(v, "\"'")
		if v == "" {
			return errors.New("请输入路径或文件名")
		}
		if !filepath.IsAbs(v) {
			if filepath.Base(v) != v {
				return errors.New("请输入绝对路径或单个文件名")
			}
			v = filepath.Join(m.s.folder, "exchange", v)
		}
		if !strings.EqualFold(filepath.Ext(v), ".txt") {
			v += ".txt"
		}
		if q == "导入 TXT" {
			p, e := load(v)
			if e != nil {
				return e
			}
			p.name = "导入 · " + p.name
			m.choose(p)
			return nil
		}
		if err := os.MkdirAll(filepath.Dir(v), 0755); err != nil {
			return err
		}
		if err := create(v, format(m.s.list[0].raw, m.cur)); err != nil {
			return err
		}
		m.msg = "已导出 " + v
	case "删除用户预设":
		p := m.s.list[m.sel]
		if err := m.s.change(p, nil, true); err != nil {
			return err
		}
		if p.path == m.base.path {
			m.base.name = "自定义"
			m.base.path = ""
		}
		m.s.list = append(m.s.list[:m.sel], m.s.list[m.sel+1:]...)
		m.sel--
		m.msg = "已备份并删除预设，当前参数不变"
	case "覆盖用户预设":
		p := m.s.list[m.sel]
		data := format(p.raw, m.cur)
		if err := m.s.change(p, data, false); err != nil {
			return err
		}
		p.values = m.cur
		p.raw = data
		m.base = p
		m.s.list[m.sel] = p
		m.msg = "已更新用户预设，按 S 应用"
	case "放弃修改并退出":
		m.quit = true
	case "替换当前草稿":
		m.choose(m.s.list[m.sel])
	}
	return nil
}
func (m *model) question() bool {
	switch m.ask {
	case "放弃修改并退出", "删除用户预设", "覆盖用户预设", "替换当前草稿":
		return true
	}
	return false
}
func (m *model) dialog(k tea.KeyMsg) error {
	if k.Type == tea.KeyEsc {
		m.ask = ""
		return nil
	}
	if m.question() {
		switch strings.ToLower(k.String()) {
		case "y":
			return m.finish()
		case "n", "enter":
			m.ask = ""
		}
		return nil
	}
	switch k.Type {
	case tea.KeyEnter:
		return m.finish()
	case tea.KeyCtrlU:
		m.input = ""
	case tea.KeyBackspace, tea.KeyCtrlH:
		r := []rune(m.input)
		if len(r) > 0 {
			m.input = string(r[:len(r)-1])
		}
	case tea.KeySpace:
		m.input += " "
	case tea.KeyRunes:
		for _, r := range k.Runes {
			if unicode.IsPrint(r) && len(m.input) < 2048 {
				m.input += string(r)
			}
		}
	}
	return nil
}
func (m *model) adjust(i, dir int) {
	f := fields[i]
	n := math.Round((m.cur[i]+float64(dir)*f.step)*1e6) / 1e6
	if !math.IsInf(n, 0) {
		m.cur[i] = math.Max(f.min, math.Min(f.max, n))
	}
}
func (m *model) openPage() error {
	path := filepath.Join(m.s.dir, "Takes.html")
	if _, err := os.Stat(path); os.IsNotExist(err) {
		path = filepath.Clean(filepath.Join(m.s.dir, "../../KiritanStudio/Takes.html"))
	}
	if _, err := os.Stat(path); err != nil {
		return err
	}
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "darwin":
		cmd = exec.Command("open", path)
	case "windows":
		cmd = exec.Command("rundll32.exe", "url.dll,FileProtocolHandler", path)
	default:
		cmd = exec.Command("xdg-open", path)
	}
	if err := cmd.Start(); err != nil {
		return err
	}
	go cmd.Wait()
	m.msg = "已请求打开逐音试听页"
	return nil
}
func (m *model) key(k tea.KeyMsg) error {
	m.msg = ""
	if m.ask != "" {
		return m.dialog(k)
	}
	key := strings.ToLower(k.String())
	switch key {
	case "ctrl+c", "q", "esc":
		if m.pending() {
			m.begin("放弃修改并退出")
		} else {
			m.quit = true
		}
	case "tab":
		m.tab = (m.tab + 1) % 4
	case "shift+tab":
		m.tab = (m.tab + 3) % 4
	case "1", "2", "3", "4":
		m.tab = int(key[0] - '1')
	case "s":
		return m.apply()
	case "n":
		m.begin("另存名称")
	case "i":
		m.begin("导入 TXT")
	case "e":
		m.begin("导出 TXT")
	case "t":
		return m.openPage()
	case "r":
		m.cur = m.base.values
		m.msg = "已恢复所载入的预设值"
	case "u":
		old := initModel(m.s)
		m.base = old.base
		m.cur = old.cur
		m.sel = old.sel
		m.msg = "已撤销未应用的修改"
	default:
		if m.tab == 3 {
			return nil
		}
		index, count := &m.row, 5
		if m.tab == 1 {
			index, count = &m.sub, len(fields)
		}
		if m.tab == 2 {
			index, count = &m.sel, len(m.s.list)
		}
		switch key {
		case "up", "k":
			*index = (*index + count - 1) % count
		case "down", "j":
			*index = (*index + 1) % count
		case "home":
			*index = 0
		case "end":
			*index = count - 1
		case "left", "right", "h", "l":
			dir := 1
			if key == "left" || key == "h" {
				dir = -1
			}
			if m.tab == 2 {
				*index = (*index + dir + count) % count
			} else {
				m.adjust(*index, dir)
			}
		case "enter":
			if m.tab == 2 {
				if m.pending() && m.cur != m.s.list[m.sel].values {
					m.begin("替换当前草稿")
				} else {
					m.choose(m.s.list[m.sel])
				}
			} else {
				m.begin("输入数值")
			}
		case "o", "d":
			if m.tab == 2 {
				if m.s.list[m.sel].builtin {
					return errors.New("内置预设只读，按 N 另存")
				}
				if key == "d" {
					m.begin("删除用户预设")
				} else {
					m.begin("覆盖用户预设")
				}
			}
		case "backspace":
			if m.tab < 2 {
				m.cur[*index] = m.base.values[*index]
			}
		}
	}
	return nil
}
func (m *model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch k := msg.(type) {
	case tea.WindowSizeMsg:
		m.width = k.Width
		m.height = k.Height
	case tea.KeyMsg:
		if err := m.key(k); err != nil {
			m.msg = "! " + err.Error()
		}
	}
	if m.quit {
		return m, tea.Quit
	}
	return m, nil
}
func run() error {
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	location := filepath.Dir(exe)
	if filepath.Base(location) == "KiritanStudio" {
		location = filepath.Clean(filepath.Join(location, "../Singers/Kiritan-CVVC"))
	}
	dir := flag.String("bank", location, "声库目录")
	check := flag.Bool("check", false, "校验配置并退出")
	flag.Parse()
	s, err := readStore(*dir)
	if err != nil {
		return err
	}
	m := initModel(s)
	if *check {
		fmt.Printf("Kiritan Settings | %s | %d parameters | %d presets\n", m.base.name, len(fields), len(s.list))
		return nil
	}
	_, err = tea.NewProgram(m, tea.WithAltScreen()).Run()
	return err
}
func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		if runtime.GOOS == "windows" && len(os.Args) == 1 {
			fmt.Println("按回车退出")
			fmt.Scanln()
		}
		os.Exit(1)
	}
}
