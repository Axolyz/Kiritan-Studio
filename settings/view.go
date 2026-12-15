package main

import (
	"fmt"
	"github.com/charmbracelet/x/ansi"
	"math"
	"os"
	"strings"
	"unicode"
)

var noColor = os.Getenv("NO_COLOR") != ""

func color(n, s string) string {
	if noColor {
		return s
	}
	return "\033[" + n + "m" + s + "\033[0m"
}
func accent(s string) string  { return color("1;36", s) }
func subdued(s string) string { return color("90", s) }
func safe(s string) string {
	return strings.Map(func(r rune) rune {
		if unicode.IsControl(r) {
			return ' '
		}
		return r
	}, s)
}
func pad(s string, n int) string { return s + strings.Repeat(" ", max(0, n-ansi.StringWidth(s))) }
func cut(s string, w int) string { return ansi.Truncate(s, max(0, w), "...") }
func delta(a, b config) int {
	n := 0
	for i, v := range a {
		if b[i] != v {
			n++
		}
	}
	return n
}
func inactive(i int, c config) bool {
	return (i == 7 && c[0] == 0) || (i >= 18 && i <= 20 && c[17] == 0) || (i >= 21 && c[1] == 0)
}
func meter(i int, x float64, width int) string {
	f := fields[i]
	limit := f.max
	if math.IsInf(limit, 1) {
		limit = math.Max(2, x)
	}
	part := int(math.Round((x - f.min) / (limit - f.min) * float64(width)))
	return accent(strings.Repeat("━", part)) + subdued(strings.Repeat("─", width-part))
}
func (m *model) line(i int, sel bool, w int) string {
	f := fields[i]
	v := m.cur[i]
	tag := "  "
	if sel {
		tag = "> "
	}
	label := f.label
	if inactive(i, m.cur) {
		label += " ·"
	}
	label = pad(label, 17)
	if sel {
		label = accent(label)
	} else if inactive(i, m.cur) {
		label = subdued(label)
	}
	part := ""
	if w >= 72 && m.tab == 1 {
		part = subdued(pad(f.key, 18))
	}
	if w >= 54 {
		size := min(20, w-40-ansi.StringWidth(part))
		part += meter(i, v, size) + "  "
	}
	value := f.show(v)
	if v != m.base.values[i] {
		value = color("1;33", value+" *")
	}
	return tag + label + part + value
}
func (m *model) View() string {
	if m.quit {
		return ""
	}
	w := min(94, m.width-2)
	height := m.height - 1
	if w < 42 || height < 14 {
		if m.question() {
			return "Y 放弃修改   N 取消"
		}
		return "KIRITAN / SETTINGS\n请放大终端至 44 × 15 以上\nQ 退出"
	}
	lines := []string{}
	add := func(s string) { lines = append(lines, " "+cut(s, w)) }
	rule := subdued(strings.Repeat("─", w))
	state := color("32", "已应用")
	if m.pending() {
		state = color("1;33", fmt.Sprintf("待应用 %d 项", delta(m.cur, m.s.disk.values)))
	}
	title := safe(m.base.name)
	if m.cur != m.base.values {
		title += " *"
	}
	add(accent("KIRITAN") + "  " + pad(cut(title, w-23), w-23) + state)
	tabs := ""
	for i, t := range []string{"常用", "全部", "预设", "帮助"} {
		text := fmt.Sprintf(" %d %s ", i+1, t)
		if i == m.tab {
			text = color("7;1", text)
		}
		tabs += text + "  "
	}
	add(tabs)
	add(rule)
	area := height - 10
	if m.tab < 2 {
		n := len(fields)
		if m.tab == 0 {
			n = 5
		}
		i := m.index()
		category := "常用设置"
		if m.tab == 1 {
			switch {
			case i < 5:
			case i < 11:
				category = "衔接与表现"
			case i < 17:
				category = "基础选音"
			case i < 21:
				category = "元音稳定性"
			default:
				category = "VC 筛选"
			}
		}
		add(subdued(fmt.Sprintf("%s    %02d / %02d", category, i+1, n)))
		start := max(0, min(i-area/2, n-area))
		for j := start; j < min(n, start+area); j++ {
			add(m.line(j, j == i, w))
		}
		f := fields[i]
		add(rule)
		add(accent(f.key) + "   " + f.limit() + "   " + subdued("预设 "+num(m.base.values[i])+"  当前文件 "+num(m.s.disk.values[i])))
		text := f.info
		if inactive(i, m.cur) {
			switch {
			case i == 7:
				text = "自然连读为 0，自动音色重排暂停。"
			case i >= 21:
				text = "独立 VC 为 0，自动选音不使用此项。"
			default:
				text = "稳定性总权重为 0，此项暂停。"
			}
		}
		add(text)
		if m.tab == 0 && height >= 20 {
			add("")
			add(subdued("  3 选择预设  /  R 恢复预设值  /  U 撤销草稿"))
			add(subdued("  * 已偏离预设值。按 S 写入后，请重开工程。"))
		}
	} else if m.tab == 2 {
		n := len(m.s.list)
		i := m.sel
		add(subdued("Enter 载入草稿    差异按当前草稿计算"))
		start := max(0, min(i-area/2, n-area))
		for j := start; j < min(n, start+area); j++ {
			p := m.s.list[j]
			tag := "用户"
			if p.builtin {
				tag = "内置"
			}
			line := "  " + pad(cut(safe(p.name), w-25), w-25) + fmt.Sprintf("%s    %2d 项不同", tag, delta(m.cur, p.values))
			if j == i {
				line = accent("> " + line[2:])
			}
			add(line)
		}
		p := m.s.list[i]
		add(rule)
		if p.builtin {
			add([]string{"Standard · 原 Extreme，保留自然连读，自动使用 VC", "CV · 仅关闭独立 VC，保留其他增强", "Basic · 基础选音和缺音补全"}[i])
		} else {
			add("O 用草稿覆盖此预设    D 删除    均有备份")
		}
		var keys []string
		for j, v := range p.values {
			if v != m.cur[j] {
				keys = append(keys, fields[j].label)
			}
		}
		if len(keys) > 0 {
			add("差异 · " + strings.Join(keys, "、"))
		} else {
			add("所有参数相同")
		}
	} else {
		for _, s := range []string{
			"1 常用   2 全部 24 项   3 预设   T 逐音试听",
			"方向键微调或回车输入。* 表示偏离载入值。",
			"Backspace 还原单项，R 还原整套，U 撤销草稿。",
			"S 应用后请重新打开普通 OpenUtau 工程。",
			"N 另存预设。I 导入和 E 导出支持 TXT 路径。",
			"ま@2 换候选，ま@CV-05-0156 固定录音。",
			"け@novc 禁用该处 VC，删除后缀恢复自动。",
			"同一份声库共用参数，USTX 不保存参数值。",
			"备份在 presets/backups，可用 I 导入恢复。",
			"配置文件  " + safe(m.s.active),
		} {
			if len(lines) >= height-4 {
				break
			}
			add(s)
		}
	}
	if m.ask != "" {
		add(rule)
		if m.question() {
			text := m.ask
			if m.tab == 2 && m.ask != "放弃修改并退出" {
				text += " " + safe(m.s.list[m.sel].name)
			}
			add(color("33", text+"？"))
			add("Y 确认   N / Esc 取消")
		} else {
			hint := "Enter 确定   Esc 取消"
			if strings.HasSuffix(m.ask, "TXT") {
				hint = "绝对路径或文件名，默认目录 presets/exchange"
			}
			add(subdued(hint))
			prompt := m.ask + " > "
			add(accent(prompt) + ansi.TruncateLeft(safe(m.input), max(0, ansi.StringWidth(m.input)-w+ansi.StringWidth(prompt)+3), "…") + "_")
		}
	} else {
		add(rule)
		if m.msg != "" {
			add(color("33", safe(m.msg)))
		} else {
			add(subdued("N 另存   I 导入   E 导出   T 逐音试听"))
		}
		if m.tab == 2 {
			add("↑↓ 选择   Enter 载入   S 应用   Q 退出")
		} else {
			add("↑↓ 选择  ←→ 调整  Enter 输入  S 应用  Q 退出")
		}
	}
	return strings.Join(lines, "\n")
}
