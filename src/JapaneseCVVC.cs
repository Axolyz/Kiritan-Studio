using System.Globalization;
using OpenUtau.Api;
using OpenUtau.Core.Ustx;

namespace Kiritan;

[Phonemizer("Kiritan Japanese CVVC", "KIRITAN CVVC", "Local", "JA")]
public sealed class JapaneseCVVC : Phonemizer {
    static readonly Dictionary<string,string> kana = BuildKana();
    static Dictionary<string,string> BuildKana() {
        var d = new Dictionary<string,string>();
        void Add(string chars, string codes) {
            var keys = chars.Split(' ');
            var values = codes.Split(' ');
            for (int i=0;i<keys.Length;i++) d[keys[i]]=values[i];
        }
        Add("あ い う え お ん を わ や ゆ よ", "a i u e o N o wa ya yu yo");
        Add("か き く け こ が ぎ ぐ げ ご", "ka ki ku ke ko ga gi gu ge go");
        Add("さ し す せ そ ざ じ ず ぜ ぞ", "sa shi su se so za ji zu ze zo");
        Add("た ち つ て と だ ぢ づ で ど", "ta chi tsu te to da ji zu de do");
        Add("な に ぬ ね の は ひ ふ へ ほ", "na ni nu ne no ha hi fu he ho");
        Add("ば び ぶ べ ぼ ぱ ぴ ぷ ぺ ぽ", "ba bi bu be bo pa pi pu pe po");
        Add("ま み む め も ら り る れ ろ", "ma mi mu me mo ra ri ru re ro");
        Add("しゃ しゅ しょ じゃ じゅ じょ ちゃ ちゅ ちぇ ちょ", "sha shu sho ja ju jo cha chu che cho");
        Add("ふぁ ふぃ ふぇ ふぉ うぃ うぇ うぉ てぃ とぅ でぃ どぅ", "fa fi fe fo wi we wo ti tu di du");
        foreach (var (k,c) in new[]{("き","k"),("ぎ","g"),("に","n"),("ひ","h"),("み","m"),("り","r"),("ぴ","p")})
            Add($"{k}ゃ {k}ゅ {k}ょ",$"{c}ya {c}yu {c}yo");
        return d;
    }
    static string Input(Note n) {
        string text=(string.IsNullOrWhiteSpace(n.phoneticHint)? n.lyric : n.phoneticHint).Trim();
        return text;
    }
    static string Read(string text) {
        string key=new(text.Select(c=>c>='ァ' && c<='ヶ' ? (char)(c-96) : c).ToArray());
        return kana.GetValueOrDefault(key,key);
    }

    // Read once at the start of each phonemization, before scoring either shortlist.
    sealed class Weights {
        static readonly HashSet<string> keys = new() {
            "stability","pitch_motion","spectrum_change","late_core","pitch_distance",
            "pitch_excess","stretch","duration_match","previous_vowel","linked_vowel",
            "matched_lead","soft_link","vc_intensity","color_match","vc_short","closure","same_source",
            "air_cleanup","short_protection","fade_adapt","ending","strength","repeat","fill_missing"
        };
        readonly Dictionary<string,double> factors = new();
        public double this[string key] => factors.GetValueOrDefault(key,key is "vc_intensity" or "color_match" or "soft_link" or "air_cleanup" or "short_protection"
                or "fade_adapt" or "ending" or "strength" or "repeat" or "fill_missing"?0:1);
        static bool Allowed(string key,double v) => double.IsFinite(v) && (key switch {
            "strength"=> v>=-100 && v<=100,
            "short_protection" or "repeat" or "fade_adapt" or "color_match" or "vc_intensity"=>v>=0 && v<=100,
            "ending" or "soft_link"=>v>=0 && v<=3 && v==Math.Truncate(v),
            "air_cleanup" or "fill_missing"=>v==0 || v==1,
            _=>v>=0
        });
        public Weights(string path) {
            if (!File.Exists(path)) return;
            int lineNo=0;
            foreach (var line in File.ReadLines(path)) {
                lineNo++;
                var text=line.Split('#',2)[0].Trim();
                if (text.Length==0) continue;
                var pair=text.Split('=',2,StringSplitOptions.TrimEntries);
                if (pair.Length!=2 || !keys.Contains(pair[0]) ||
                    !double.TryParse(pair[1],NumberStyles.Float,CultureInfo.InvariantCulture,out var factor) ||
                    !Allowed(pair[0],factor) || !factors.TryAdd(pair[0],factor))
                    throw new InvalidDataException($"Invalid or duplicate weight at {path}:{lineNo}: {text}");
            }
        }
    }
    Weights w=new(null);
    sealed record Unit(string Alias,string Solo,string Clip,double Start,double Anchor,double End,
                       double Release,double Midi,double Usable,string Style,string Before,
                       double Spread,double Drift,bool Late,double Pad,double Consonant,string Following,bool Soft,double[] Tail,double[] Lead,double Strength) {
        public double Score(double tone,double duration,string prev,Weights w) {
            double delta=Math.Abs(Midi-tone);
            double s=w["pitch_distance"]*delta+w["pitch_excess"]*.25*Math.Pow(Math.Max(0,delta-2),2);
            if (duration==0) return s+w["vc_short"]*Math.Max(0,80-Usable)/55;
            double ratio=Math.Log2(duration/Usable);
            s+=w["stretch"]*1.6*Math.Max(0,ratio)+w["duration_match"]*.22*Math.Abs(ratio);
            s+=w["stability"]*(w["pitch_motion"]*Math.Min(Spread/8000,.06)
                +(Late ? w["late_core"]*.55 : 0)+w["spectrum_change"]*Math.Min(.2*Drift,.06));
            if (prev!=Before) s+=(prev!="" ? w["previous_vowel"]*.35 : 0)
                +(Style=="linked" ? w["linked_vowel"]*.7 : 0);
            return s;
        }
    }
    Dictionary<string,List<Unit>> units=new();
    HashSet<string> variants=new(StringComparer.Ordinal);
    string loaded;
    DateTime stamp;
    public override void SetSinger(USinger singer) {
        var path=string.IsNullOrEmpty(singer?.Location)? null : Path.Combine(singer.Location,"units.tsv");
        if (!File.Exists(path)) { units=new(); variants.Clear(); loaded=null; return; }
        var version=File.GetLastWriteTimeUtc(path);
        if (path==loaded && version==stamp) return;
        var next=new Dictionary<string,List<Unit>>();
        foreach (var line in File.ReadLines(path).Skip(1)) {
            var r=line.Split('\t');
            double Num(int i,double fallback=0)=> r[i]==""? fallback : double.Parse(r[i],CultureInfo.InvariantCulture);
            if (!next.TryGetValue(r[2],out var list)) next[r[2]]=list=new();
            double[] Bands(int i) => r[i]=="" ? Array.Empty<double>() : r[i].Split(',').Select(x=>double.Parse(x,CultureInfo.InvariantCulture)).ToArray();
            list.Add(new Unit(r[0],r[1],r[3],Num(4),Num(5),Num(6),Num(7),Num(8),Num(9),r[10],r[11],Num(12),Num(13,.1),r[14].Contains("late_core"),Num(15),Num(16),r[17],r[18]=="1",Bands(19),Bands(20),Num(21)));
        }
        variants=File.ReadLines(Path.Combine(singer.Location,"variants.txt")).ToHashSet(StringComparer.Ordinal);
        units=next;
        loaded=path;
        stamp=version;
    }

    // Shortlist by base score. The supplementary terms affect ordering only.
    (Unit unit,double cost)[] Best(string key,int tone,double duration,string prev) =>
        units.TryGetValue(key,out var list)
        ? list.Select(u=>(u,u.Score(tone,duration,prev,w))).OrderBy(p=>p.Item2).Take(30).ToArray()
        : new (Unit,double)[]{(null,0)};

    readonly Dictionary<int,(string cv,string vc,int offset)> plan=new();
    public override void SetUp(Note[][] notes,UProject project,UTrack track) {
        plan.Clear();
        w=new Weights(loaded==null? null : Path.Combine(Path.GetDirectoryName(loaded),"weights.txt"));
        string vowel="";
        double lastMs=0;
        Unit prior=null;
        var recent=new Queue<string>();
        double vcLevel=0;
        double Gate(double strict,double middle,double open) =>
            vcLevel==50 ? middle : vcLevel<50 ? strict+(middle-strict)*vcLevel/50 : middle+(open-middle)*(vcLevel-50)/50;
        for (int i=0;i<notes.Length;i++) {
            var n=notes[i][0];
            var end=notes[i][^1];
            var prev=i>0?notes[i-1][^1]:default;
            string before=i>0 && prev.position+prev.duration==n.position?vowel:"";
            double dur=Math.Max(.01,Math.Round(timeAxis.MsBetweenTickPos(n.position,end.position+end.duration),2));
            var parts=Input(n).Split('@',StringSplitOptions.TrimEntries);
            string key=Read(parts[0]);
            if(key=="ー") key=before;
            if(before=="") recent.Clear();
            void Fail(string why) {
                plan[n.position]=("missing-"+why+"-"+key,null,0);
                vowel="";prior=null;lastMs=0;
            }
            void Remember(string id) {
                recent.Enqueue(id);
                if(recent.Count>4)recent.Dequeue();
                vowel=key[^1..];lastMs=dur;
            }
            var opts=parts.Skip(1).ToArray();
            bool Has(string tag)=>opts.Contains(tag);
            string locked=opts.FirstOrDefault(x=>x.StartsWith("="))?[1..];
            string donor=opts.FirstOrDefault(x=>x.StartsWith("CV-") || x.StartsWith("V-"));
            int rank=1;
            bool invalid=opts.Distinct().Count()!=opts.Length || opts.Count(x=>x is "solo" or "lead" or "short" or "tiny" or "normal")>1
                         || (Has("vc") && opts.Any(x=>x!="vc" && x!=donor && !int.TryParse(x,out _)))
                         || opts.Count(x=>int.TryParse(x,out _) || x==donor)>1;
            foreach(var op in opts) {
                if(int.TryParse(op,out var r)) { rank=r; continue; }
                if(op!=donor && op!="="+locked && op is not ("vc" or "novc" or "solo" or "lead" or "normal" or "short" or "tiny" or "end" or "clean"))invalid=true;
            }
            if(invalid || key.Length==0 || Has("end") && Has("clean")) {Fail("option");continue;}
            if(locked!=null) {
                // An exact take bypasses all incoming connection and ending choices.
                var pinned=units.GetValueOrDefault(key)?.FirstOrDefault(u=>locked==u.Alias || locked.EndsWith("-"+u.Alias,StringComparison.Ordinal));
                bool extra=locked=="J-"+key || (key=="pyu" && locked is "K-17-0064" or "K-17-0403") || key=="che" && locked=="K-08-0158";
                if(opts.Length!=1 || !variants.Contains(locked) || (pinned==null && !extra) || key.Contains(' ')){Fail("lock");continue;}
                prior=pinned;Remember(pinned?.Alias??locked);plan[n.position]=(locked,null,0);continue;
            }
            if (!units.ContainsKey(key) || key.Contains(' ')) {
                if(w["fill_missing"]==1 && variants.Contains("J-"+key) && opts.Length==0) {
                    prior=null;Remember("J-"+key);plan[n.position]=("J-"+key,null,0);
                } else Fail("phone");
                continue;
            }
            bool manual=Has("solo") || Has("lead") || Has("normal") || Has("short") || Has("tiny");
            vcLevel=Has("vc")?100:Has("novc") || manual || Has("end") ? 0 : w["vc_intensity"];
            double gap=i==notes.Length-1?double.PositiveInfinity:
                timeAxis.MsBetweenTickPos(end.position+end.duration,notes[i+1][0].position);
            int ending=Has("clean")?0:Has("end")?1:gap<50?0:(int)w["ending"];
            if(ending==3)ending=gap>=240?2:gap>=90?1:0;
            bool fast=before!="" && lastMs<=80+w["short_protection"] && w["short_protection"]>0;
            var right=Best(key,n.tone,dur,before);
            bool CanLead(Unit c) => !Has("vc") && (!manual || Has("lead")) && (w["matched_lead"]>0 || Has("lead")) && before!="" && before==c.Before
                                  && c.Pad>=15 && c.Pad+c.Consonant<=lastMs*.83;
            double targetCap=Math.Min(160,lastMs*(key is "shi" or "fu" or "tsu" || key.StartsWith("s") || key.StartsWith("ch") ? .54 : .46));
            double Rank(Unit c,double cost) => cost + (before!="" ? Math.Max(0,c.Consonant-targetCap)*.016 : 0)
                        - (CanLead(c) ? .40*w["matched_lead"] : 0);
            double Adjust(Unit c) {
                double bonus=c.Strength*w["strength"]*.009;
                if(recent.Contains(c.Alias))bonus-=.009*w["repeat"];
                if(ending>0 && variants.Contains("E-"+c.Alias))bonus+=.45;
                if(fast)bonus-=.00015*w["short_protection"]*Math.Max(0,Math.Min(60,c.Consonant-lastMs*.55));
                return bonus;
            }
            var ranked=right.OrderBy(x=>Rank(x.unit,x.cost)-Adjust(x.unit)).ToArray();
            if(rank<1 || rank>ranked.Length){Fail("rank");continue;}
            var cv=donor==null?ranked[rank-1].unit:units[key].FirstOrDefault(c=>c.Alias==donor);
            if(cv==null){Fail("donor");continue;}
            // Only compare actual matching vowel leads. Do not turn a direct onset into a lead.
            if(rank==1 && donor==null && !Has("1") && w["color_match"]>0 && prior!=null && CanLead(cv)) {
                double Distance(Unit c) {
                    double sum=0;
                    for(int j=0;j<24;j++) sum+=Math.Pow(prior.Tail[j]-c.Lead[j],2);
                    return Math.Sqrt(sum);
                }
                cv=right.Where(x=>CanLead(x.unit)).OrderBy(x=>Rank(x.unit,x.cost)-Adjust(x.unit)
                     + w["color_match"]*.006*Distance(x.unit)).First().unit;
            }
            prior=cv;
            Unit vc=null;
            double span=0, minimum=double.PositiveInfinity;
            if (vcLevel>0 && !CanLead(cv) && before is "a" or "i" or "u" or "e" or "o"
                && key.Length>1 && lastMs>=Gate(260,147,115) && dur>=Gate(165,95,70) && cv.Style!="single_attack"
                && cv.Consonant>=32 && cv.Consonant<182) {
                var left=Best(before+" "+key[..^1],prev.tone,0,"");
                foreach (var (v,score) in left) {
                    if (v==null || v.Style!=cv.Style || v.Usable<Gate(85,52,52) || Math.Abs(v.Midi-prev.tone)>Gate(1,3.7,4.5)) continue;
                    if ((key[..^1] is "j" or "ts" or "ch" or "z") && v.Following!=key[^1..]) continue;
                    double diff=Math.Abs(v.Consonant-cv.Consonant);
                    double fraction=v.Consonant/cv.Consonant;
                    if (diff>Gate(7,23,34) || fraction<Gate(.92,.78,.68) || fraction>Gate(1.09,1.28,1.43)) continue;
                    double occupied=(cv.Anchor-cv.Start+v.End-v.Anchor)*1000;
                    if (lastMs-occupied<Math.Max(Gate(155,95,75),.35*lastMs) || occupied>lastMs*Gate(.32,.5,.5)) continue;
                    double s=score+diff*.023+(v.Following==key[^1..]?0:.45);
                    if (cv.Style=="gap") s+=w["closure"]*Math.Abs((v.End-v.Anchor)-(cv.Release-cv.Start))*9;
                    if (v.Clip==cv.Clip && Math.Abs(cv.Start-v.End)<.00001) s-=w["same_source"]*.65;
                    if (s<minimum && s<Gate(.7,3.75,5)) { minimum=s; vc=v; span=occupied; }
                }
            }
            if (vc!=null) {
                // Place the VC on the preceding note. Keep at least half its duration for its own attack.
                int start=notes[i-1][0].position;
                double lead=Math.Min(.5*lastMs,Math.Max(15,span+6));
                int pos=timeAxis.MsPosToTickPos(timeAxis.TickPosToMsPos(n.position)-lead);
                if (n.position-start>=2) {
                    pos=Math.Clamp(pos,start+1,n.position-1);
                    plan[start]=(plan[start].cv,vc.Alias,pos-start);
                } else vc=null;
            }
            string main=vc!=null ? cv.Alias : CanLead(cv) ? "L-"+cv.Alias
                : before!="" && key.Length>1 ? "F-"+cv.Alias : cv.Solo;
            // Keep the original timing and donor. Only change the directly linked, unmatched onset.
            if (cv.Soft && before!=cv.Before && main.StartsWith("F-", StringComparison.Ordinal)) {
                // If OpenUtau has to compress this onset, more overlap can also move the effective start.
                var mode = (int)w["soft_link"];
                bool fade = (mode is 2 or 3) && cv.Consonant <= lastMs * .5;
                bool soften = mode is 1 or 3;
                main = (soften ? (fade ? "M-" : "X-") : (fade ? "D-" : "F-")) + cv.Alias;
            }
            if(Has("vc") && vc==null){Fail("unsafe-vc");continue;}
            if(Has("lead") && !CanLead(cv)){Fail("lead");continue;}
            if(Has("solo"))main=cv.Solo;
            if(Has("normal"))main=key.Length>1?"F-"+cv.Alias:cv.Solo;
            if(Has("short") || Has("tiny")) {
                main=(Has("tiny")?"T-":"Q-")+cv.Alias;
                if(!variants.Contains(main)){Fail("short");continue;}
            }
            if(vc==null && !manual) {
                bool tiny=lastMs<=90 && w["short_protection"]>=50;
                if(fast && !CanLead(cv) && !main.StartsWith("X-") && !main.StartsWith("M-") && cv.Consonant>lastMs*.44) {
                    string shortName=(tiny?"T-":"Q-")+cv.Alias;
                    if(variants.Contains(shortName))main=shortName;
                }
                // No extra overlap on very short notes, or on an existing L / soft-link join.
                if(before!="" && w["fade_adapt"]>0 && (main=="F-"+cv.Alias || main==cv.Alias)
                    && lastMs>=260-1.6*w["fade_adapt"] && cv.Consonant<=.5*lastMs
                    && variants.Contains("C-"+cv.Alias)) main="C-"+cv.Alias;
            }
            if(w["air_cleanup"]>0 && variants.Contains("A-"+main)) main="A-"+main;
            if(ending>0) {
                if(ending==2 && variants.Contains("B-"+main))main="B-"+main;
                else if(variants.Contains("E-"+main))main="E-"+main;
                else if(Has("end")) {Fail("end");continue;}
            }
            plan[n.position]=(main,null,0);
            Remember(cv.Alias);
        }
    }
    public override Result Process(Note[] notes,Note? prev,Note? next,Note? prevNeighbour,Note? nextNeighbour,Note[] prevs) {
        if (!plan.TryGetValue(notes[0].position,out var x)) return MakeSimpleResult("missing-"+Input(notes[0]));
        if (x.vc==null) return MakeSimpleResult(x.cv);
        return new Result { phonemes = new Phoneme[] {
            new() { phoneme=x.cv, position=0 }, new() { phoneme=x.vc, position=x.offset }
        }};
    }
}
