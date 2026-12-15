package main

import (
	"bytes"
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
	"unicode"
)

type field struct {
	key, label, info string
	min, max, step   float64
	options          []string
}

func weight(key, label, info string) field  { return field{key, label, info, 0, math.Inf(1), .1, nil} }
func percent(key, label, info string) field { return field{key, label, info, 0, 100, 5, nil} }
func choice(key, label, info string, options ...string) field {
	return field{key, label, info, 0, float64(len(options) - 1), 1, options}
}

var fields = [...]field{
	weight("matched_lead", "自然连读", "1 为常规，1.5 优先保留同元音前导。降低后可能增加独立 VC。"),
	percent("vc_intensity", "独立 VC", "0 关闭，50 严格，100 放宽。已有自然连读的地方不另插 VC。"),
	percent("short_protection", "短音保护", "快歌建议 100。50 起可用极短切片，辅音太短时试 40。"),
	choice("ending", "句尾处理", "自动模式根据下一处休止长度选择。没有合适切片时用普通尾。", "普通", "自然", "较长", "自动"),
	{"strength", "演唱力度", "负值偏柔，正值偏有力。只调整选音，不直接改变音量。", -100, 100, 5, nil},
	percent("fade_adapt", "分类淡化", "越高越多位置使用分类重叠。衔接太黏时试 50。"),
	choice("soft_link", "连读柔化", "仅处理部分前元音不匹配的起音。", "关闭", "衰减", "加长重叠", "两者"),
	percent("color_match", "音色匹配", "在可自然连读的候选中，优先选择与前音频谱接近的素材。"),
	percent("repeat", "重复回避", "降低同一句最近四次使用过的录音排名。希望重复一致时调低。"),
	choice("air_cleanup", "气流清理", "减少少数独立起音前残留的低频。", "关闭", "开启"),
	choice("fill_missing", "拗音补全", "用拼合素材补九个拗音。关闭后部分读音会缺音。", "关闭", "开启"),
	weight("pitch_distance", "音高距离", "越高越偏好接近目标音高的素材，主音和 VC 共用。"),
	weight("pitch_excess", "大音差惩罚", "额外回避偏离目标音高超过两个半音的素材。"),
	weight("stretch", "拉长惩罚", "优先选用有足够长可用元音的录音。"),
	weight("duration_match", "时长匹配", "同时回避大幅拉长和压缩。"),
	weight("previous_vowel", "前元音匹配", "减少原始前元音与当前上下文不匹配的选音。"),
	weight("linked_vowel", "连读元音", "减少前音不匹配时依赖原连读环境的选音。"),
	weight("stability", "稳定性总权重", "控制音高波动、频谱变化和稳定段延迟三项。设为 0 可停用。"),
	weight("pitch_motion", "音高波动", "减少录音内音高起伏大的候选，默认影响较小。"),
	weight("spectrum_change", "频谱变化", "减少频谱变化大的候选，默认影响较小。"),
	weight("late_core", "稳定段延迟", "减少稳定元音出现较晚的候选。"),
	weight("vc_short", "短 VC 惩罚", "回避可用段不足 80 ms 的独立 VC。"),
	weight("closure", "闭塞匹配", "让塞音两侧的闭塞时长更匹配。"),
	weight("same_source", "同源 VC", "优先选择原录音中相邻的 VC 和主音。"),
}

type config [len(fields)]float64

func (f field) limit() string {
	if math.IsInf(f.max, 1) {
		return "≥ 0"
	}
	return num(f.min) + " .. " + num(f.max)
}
func num(v float64) string { return strconv.FormatFloat(v, 'g', -1, 64) }
func (f field) show(v float64) string {
	if f.options != nil {
		return num(v) + " " + f.options[int(v)]
	}
	return num(v)
}
func (f field) parse(s string) (float64, error) {
	s = strings.TrimSpace(s)
	v, err := strconv.ParseFloat(s, 64)
	if err != nil || strings.ContainsAny(s, "_xX") || math.IsNaN(v) || math.IsInf(v, 0) || v < f.min || v > f.max || (f.options != nil && math.Trunc(v) != v) {
		return 0, fmt.Errorf("%s 需要有效%s数值，范围 %s", f.key, map[bool]string{true: "整数"}[f.options != nil], f.limit())
	}
	return v, nil
}
func split(line string) (string, string) {
	line = strings.TrimSpace(strings.SplitN(line, "#", 2)[0])
	a, b, _ := strings.Cut(line, "=")
	return strings.TrimSpace(a), strings.TrimSpace(b)
}
func parse(data []byte) (config, error) {
	var c config
	seen := map[string]bool{}
	for i, line := range strings.Split(strings.TrimPrefix(string(data), "\ufeff"), "\n") {
		k, s := split(line)
		if strings.TrimSpace(strings.SplitN(line, "#", 2)[0]) == "" {
			continue
		}
		if seen[k] {
			return c, fmt.Errorf("第 %d 行重复参数 %s", i+1, k)
		}
		for j, f := range fields {
			if f.key == k {
				v, err := f.parse(s)
				if err != nil {
					return c, err
				}
				c[j] = v
				seen[k] = true
				break
			}
		}
		if !seen[k] {
			return c, fmt.Errorf("第 %d 行未知参数 %s", i+1, k)
		}
	}
	for _, f := range fields {
		if !seen[f.key] {
			return c, fmt.Errorf("缺少 %s，需要完整的 24 项配置", f.key)
		}
	}
	return c, nil
}
func format(template []byte, c config) []byte {
	lines := strings.Split(string(template), "\n")
	for i, line := range lines {
		k, s := split(strings.TrimPrefix(line, "\ufeff"))
		if k == "" {
			continue
		}
		for j, f := range fields {
			if f.key == k {
				if v, e := f.parse(s); e != nil || v != c[j] {
					a, b, _ := strings.Cut(line, "=")
					lines[i] = a + "=" + strings.Replace(b, s, num(c[j]), 1)
				}
				break
			}
		}
	}
	return []byte(strings.Join(lines, "\n"))
}

type profile struct {
	name, path string
	values     config
	raw        []byte
	builtin    bool
}
type store struct {
	dir, folder, active string
	list                []profile
	disk                profile
}

func load(path string) (profile, error) {
	p := profile{path: path, name: strings.TrimSuffix(filepath.Base(path), filepath.Ext(path))}
	info, err := os.Stat(path)
	if err != nil {
		return p, err
	}
	if !info.Mode().IsRegular() || info.Size() > 128*1024 {
		return p, errors.New("需要小于 128 KiB 的 TXT 文件")
	}
	p.raw, err = os.ReadFile(path)
	if err == nil {
		p.values, err = parse(p.raw)
	}
	return p, err
}
func readStore(dir string) (store, error) {
	s := store{dir: dir, folder: filepath.Join(dir, "presets"), active: filepath.Join(dir, "weights.txt")}
	// The existing Mac installer keeps the tools beside Singers and Plugins.
	if _, e := os.Stat(s.folder); os.IsNotExist(e) {
		top := filepath.Clean(filepath.Join(dir, "../.."))
		for _, d := range []string{filepath.Join(top, "KiritanStudio", "presets"), filepath.Join(top, "presets")} {
			if _, e := os.Stat(filepath.Join(d, "Standard.txt")); e == nil {
				s.folder = d
				break
			}
		}
	}
	var err error
	if s.disk, err = load(s.active); err != nil {
		return s, fmt.Errorf("weights.txt · %w", err)
	}
	for _, k := range []string{"Standard", "CV", "Basic"} {
		p, e := load(filepath.Join(s.folder, k+".txt"))
		if e != nil {
			return s, fmt.Errorf("%s · %w", k, e)
		}
		p.builtin = true
		s.list = append(s.list, p)
	}
	entries, err := os.ReadDir(filepath.Join(s.folder, "user"))
	if err != nil && !os.IsNotExist(err) {
		return s, err
	}
	for _, entry := range entries {
		if !entry.Type().IsRegular() || !strings.HasSuffix(entry.Name(), ".txt") {
			continue
		}
		p, e := load(filepath.Join(s.folder, "user", entry.Name()))
		if e == nil {
			s.list = append(s.list, p)
		} else {
			return s, fmt.Errorf("用户预设 %s 无法读取，请移出 user 文件夹再启动 · %w", entry.Name(), e)
		}
	}
	return s, nil
}
func safeName(name string) bool {
	if name == "" || len([]rune(name)) > 45 || strings.HasSuffix(name, ".") || strings.ContainsAny(name, "/\\:*?\"<>|") || strings.IndexFunc(name, unicode.IsControl) >= 0 {
		return false
	}
	stem := strings.ToUpper(strings.TrimSpace(strings.Split(name, ".")[0]))
	switch stem {
	case "", "PRN", "AUX", "NUL", "CON", "STANDARD", "CV", "BASIC":
		return false
	}
	return !(len(stem) == 4 && (strings.HasPrefix(stem, "COM") || strings.HasPrefix(stem, "LPT")) && stem[3] >= '0' && stem[3] <= '9')
}
func create(path string, data []byte) error {
	file, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		return err
	}
	_, err = file.Write(data)
	if err == nil {
		err = file.Sync()
	}
	if e := file.Close(); err == nil {
		err = e
	}
	if err != nil {
		os.Remove(path)
	}
	return err
}
func (s store) backup(old profile) error {
	dir := filepath.Join(s.folder, "backups")
	if err := os.MkdirAll(dir, 0755); err != nil {
		return err
	}
	return create(filepath.Join(dir, time.Now().Format("20060102-150405.000000000")+"-"+filepath.Base(old.path)), old.raw)
}
func (s store) change(old profile, data []byte, remove bool) error {
	if old.builtin {
		return errors.New("内置预设只读")
	}
	info, err := os.Lstat(old.path)
	if err != nil {
		return err
	}
	if !info.Mode().IsRegular() {
		return errors.New("仅可修改普通文件")
	}
	current, err := os.ReadFile(old.path)
	if err != nil {
		return err
	}
	if !bytes.Equal(current, old.raw) {
		return errors.New("文件已在外部修改，请退出后重新打开")
	}
	if err = s.backup(old); err != nil {
		return err
	}
	if remove {
		return os.Remove(old.path)
	}
	file, err := os.CreateTemp(filepath.Dir(old.path), ".settings-*")
	if err != nil {
		return err
	}
	defer os.Remove(file.Name())
	_, err = file.Write(data)
	if err == nil {
		err = file.Sync()
	}
	if e := file.Close(); err == nil {
		err = e
	}
	if err != nil {
		return err
	}
	if err = os.Chmod(file.Name(), info.Mode().Perm()); err != nil {
		return err
	}
	return os.Rename(file.Name(), old.path)
}
