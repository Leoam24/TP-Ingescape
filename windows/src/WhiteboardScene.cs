using System;
using System.Collections.Generic;

namespace LexiSiege
{
    public sealed class SceneElementSpec
    {
        public string Key;
        public string Kind; // "shape" or "text"
        public Dictionary<string, object> Props = new Dictionary<string, object>();

        public SceneElementSpec(string key, string kind)
        {
            Key = key;
            Kind = kind;
        }
    }

    public sealed class RenderCommand
    {
        public string Op;
        public string Key;
        public object[] Args;

        public RenderCommand(string op, string key, params object[] args)
        {
            Op = op;
            Key = key;
            Args = args;
        }
    }

    public sealed class WhiteboardSceneDiff
    {
        private static readonly string[] StringProps = { "text", "color", "fill", "stroke" };
        private static readonly string[] DoubleProps = { "width", "height", "strokeWidth" };
        private readonly Dictionary<string, SceneElementSpec> _current = new Dictionary<string, SceneElementSpec>();

        public void Reset()
        {
            _current.Clear();
        }

        private static string HpColor(double ratio)
        {
            if (ratio > 0.55) return GameConfig.HpGood;
            if (ratio > 0.25) return GameConfig.HpWarn;
            return GameConfig.HpLow;
        }

        private static double BarWidth(int current, int maximum, double fullWidth)
        {
            if (maximum <= 0) return 0.0;
            double ratio = Math.Max(0.0, Math.Min(1.0, (double)current / maximum));
            double val = Math.Round(Math.Max(current > 0 ? 2.0 : 0.0, fullWidth * ratio), 1);
            return val;
        }

        private static int ReadInt(Dictionary<string, object> dict, string key, int fallback)
        {
            object val;
            if (dict != null && dict.TryGetValue(key, out val) && val != null)
            {
                try { return Convert.ToInt32(val); } catch { }
            }
            return fallback;
        }

        private static double ReadDouble(Dictionary<string, object> dict, string key, double fallback)
        {
            object val;
            if (dict != null && dict.TryGetValue(key, out val) && val != null)
            {
                try { return Convert.ToDouble(val); } catch { }
            }
            return fallback;
        }

        private static string ReadString(Dictionary<string, object> dict, string key, string fallback)
        {
            object val;
            if (dict != null && dict.TryGetValue(key, out val) && val != null)
            {
                return val.ToString();
            }
            return fallback;
        }

        private static Dictionary<string, object> ReadChild(Dictionary<string, object> dict, string key)
        {
            object val;
            if (dict != null && dict.TryGetValue(key, out val))
            {
                return val as Dictionary<string, object>;
            }
            return null;
        }

        private static SceneElementSpec MakeShape(
            string key, string shape, double x, double y, double w, double h,
            string fill, string stroke, double strokeWidth)
        {
            var spec = new SceneElementSpec(key, "shape");
            spec.Props["shape"] = shape;
            spec.Props["x"] = x;
            spec.Props["y"] = y;
            spec.Props["width"] = w;
            spec.Props["height"] = h;
            spec.Props["fill"] = fill;
            spec.Props["stroke"] = stroke;
            spec.Props["strokeWidth"] = strokeWidth;
            return spec;
        }

        private static SceneElementSpec MakeText(string key, string text, double x, double y, string color)
        {
            var spec = new SceneElementSpec(key, "text");
            spec.Props["text"] = text;
            spec.Props["x"] = x;
            spec.Props["y"] = y;
            spec.Props["color"] = color;
            return spec;
        }

        public static List<SceneElementSpec> BuildLayout(Dictionary<string, object> snapshot, int width, int height)
        {
            int w = Math.Max(560, width > 0 ? width : 800);
            int h = Math.Max(420, height > 0 ? height : 600);
            string state = ReadString(snapshot, "state", GameConfig.StateIdle);
            string mode = ReadString(snapshot, "mode", "solo");
            string banner = ReadString(snapshot, "banner", "LexiSiege Arena");
            var p1 = ReadChild(snapshot, "p1");
            var p2 = ReadChild(snapshot, "p2");

            var list = new List<SceneElementSpec>();
            list.Add(MakeShape("banner_bg", "rectangle", 20.0, 14.0, w - 40.0, 44.0,
                GameConfig.PanelBg, GameConfig.PanelBorder, 2.0));
            list.Add(MakeText("banner_text", banner, 32.0, 24.0, GameConfig.TextPrimary));

            if (state == GameConfig.StateIdle)
            {
                list.Add(MakeShape("idle_card", "rectangle", 40.0, 86.0, w - 80.0, 180.0,
                    GameConfig.PanelBg, GameConfig.P1Primary, 2.0));
                list.Add(MakeText("idle_title", "LEXISIEGE ARENA — Choisissez un mode",
                    64.0, 114.0, GameConfig.ComboColor));
                list.Add(MakeText("idle_help", "Chat : !solo | !1v1 | !vocal (ou fenetre LexiSiege.exe)",
                    64.0, 168.0, GameConfig.TextPrimary));
                return list;
            }

            bool isSoloOrVocal = state == GameConfig.StateSoloBoss
                || state == GameConfig.StateVocalTraining
                || (state == GameConfig.StateGameOver && (mode == "solo" || mode == "vocal"));

            if (isSoloOrVocal)
            {
                double barW = w - 120.0;
                if (mode == "solo")
                {
                    int bossHp = ReadInt(snapshot, "boss_hp", 0);
                    int bossMax = Math.Max(1, ReadInt(snapshot, "boss_max_hp", GameConfig.DefaultBossMaxHp));
                    double ratio = (double)bossHp / bossMax;

                    list.Add(MakeShape("boss_avatar", "ellipse", (w / 2.0) - 32.0, 70.0, 64.0, 64.0,
                        GameConfig.BossPrimary, GameConfig.TextPrimary, 3.0));
                    list.Add(MakeShape("boss_hp_bg", "rectangle", 60.0, 144.0, barW, 22.0,
                        "#0F172A", GameConfig.PanelBorder, 2.0));
                    list.Add(MakeShape("boss_hp_fill", "rectangle", 60.0, 144.0, BarWidth(bossHp, bossMax, barW), 22.0,
                        HpColor(ratio), "transparent", 0.0));
                    list.Add(MakeText("boss_hp_label",
                        string.Format("BOSS : {0} / {1} PV", bossHp, bossMax),
                        60.0, 174.0, "#0F172A"));
                }
                else
                {
                    int wordsOk = ReadInt(p1, "words_ok", 0);
                    int goal = Math.Max(1, ReadInt(snapshot, "vocal_goal", GameConfig.VocalTargetWords));
                    double avgConf = ReadDouble(snapshot, "vocal_avg_confidence", 0.0);

                    list.Add(MakeShape("vocal_bg", "rectangle", 60.0, 110.0, barW, 26.0,
                        "#0F172A", GameConfig.PanelBorder, 2.0));
                    list.Add(MakeShape("vocal_fill", "rectangle", 60.0, 110.0, BarWidth(wordsOk, goal, barW), 26.0,
                        GameConfig.HpGood, "transparent", 0.0));
                    list.Add(MakeText("vocal_label",
                        string.Format("PROGRESSION ORALE : {0}/{1} mots | Clarte {2}%", wordsOk, goal, avgConf),
                        60.0, 148.0, "#0F172A"));
                }

                int p1Hp = ReadInt(p1, "hp", 100);
                int p1Max = Math.Max(1, ReadInt(p1, "max_hp", 100));
                string word = ReadString(p1, "target_word", "-");
                if (string.IsNullOrEmpty(word)) word = "-";
                int combo = ReadInt(p1, "combo", 1);
                int streak = ReadInt(p1, "streak", 0);
                double wpm = ReadDouble(p1, "wpm", 0.0);
                double acc = ReadDouble(p1, "accuracy", 100.0);
                double cardY = Math.Max(206.0, h - 205.0);

                list.Add(MakeShape("word_card", "rectangle", 60.0, cardY, w - 120.0, 84.0,
                    GameConfig.PanelBg, combo > 1 ? GameConfig.ComboColor : GameConfig.P1Primary, 3.0));
                list.Add(MakeText("word_text", "MOT CIBLE : " + word,
                    84.0, cardY + 26.0, GameConfig.TextPrimary));
                list.Add(MakeText("combo_text",
                    string.Format("COMBO x{0} (serie {1})", combo, streak),
                    60.0, cardY + 98.0, "#B45309"));
                list.Add(MakeText("stats_text",
                    string.Format("Joueur : {0}/{1} PV | {2} WPM | Precision {3}%", p1Hp, p1Max, wpm, acc),
                    60.0, cardY + 130.0, "#334155"));
                return list;
            }

            // Mode 1vs1 (Bataille de Châteaux)
            double halfW = (w - 80.0) / 2.0;
            int c1Hp = ReadInt(p1, "hp", GameConfig.DefaultCastleMaxHp);
            int c1Max = Math.Max(1, ReadInt(p1, "max_hp", GameConfig.DefaultCastleMaxHp));
            int c2Hp = ReadInt(p2, "hp", GameConfig.DefaultCastleMaxHp);
            int c2Max = Math.Max(1, ReadInt(p2, "max_hp", GameConfig.DefaultCastleMaxHp));
            double p2X = (w / 2.0) + 12.0;

            list.Add(MakeShape("p1_castle", "rectangle", 28.0, 82.0, halfW, 190.0,
                GameConfig.PanelBg, GameConfig.P1Primary, 3.0));
            list.Add(MakeText("p1_title",
                string.Format("CHATEAU J1 : {0}/{1} PV (Bouclier {2})", c1Hp, c1Max, ReadInt(p1, "shield", 0)),
                40.0, 98.0, GameConfig.P1Primary));
            list.Add(MakeShape("p1_hp_bg", "rectangle", 40.0, 132.0, halfW - 24.0, 22.0,
                "#0F172A", GameConfig.PanelBorder, 1.0));
            list.Add(MakeShape("p1_hp_fill", "rectangle", 40.0, 132.0, BarWidth(c1Hp, c1Max, halfW - 24.0), 22.0,
                HpColor((double)c1Hp / c1Max), "transparent", 0.0));
            list.Add(MakeText("p1_word", "Mot J1 : " + ReadString(p1, "target_word", "-"),
                40.0, 176.0, GameConfig.TextPrimary));
            list.Add(MakeText("p1_stats",
                string.Format("{0} WPM | x{1}", ReadDouble(p1, "wpm", 0.0), ReadInt(p1, "combo", 1)),
                40.0, 214.0, GameConfig.TextMuted));

            list.Add(MakeShape("p2_castle", "rectangle", p2X, 82.0, halfW, 190.0,
                GameConfig.PanelBg, GameConfig.P2Primary, 3.0));
            list.Add(MakeText("p2_title",
                string.Format("CHATEAU J2 : {0}/{1} PV (Bouclier {2})", c2Hp, c2Max, ReadInt(p2, "shield", 0)),
                p2X + 12.0, 98.0, GameConfig.P2Primary));
            list.Add(MakeShape("p2_hp_bg", "rectangle", p2X + 12.0, 132.0, halfW - 24.0, 22.0,
                "#0F172A", GameConfig.PanelBorder, 1.0));
            list.Add(MakeShape("p2_hp_fill", "rectangle", p2X + 12.0, 132.0, BarWidth(c2Hp, c2Max, halfW - 24.0), 22.0,
                HpColor((double)c2Hp / c2Max), "transparent", 0.0));
            list.Add(MakeText("p2_word", "Mot J2 : " + ReadString(p2, "target_word", "-"),
                p2X + 12.0, 176.0, GameConfig.TextPrimary));
            list.Add(MakeText("p2_stats",
                string.Format("{0} WPM | x{1}", ReadDouble(p2, "wpm", 0.0), ReadInt(p2, "combo", 1)),
                p2X + 12.0, 214.0, GameConfig.TextMuted));

            return list;
        }

        public List<RenderCommand> Diff(List<SceneElementSpec> desired)
        {
            var commands = new List<RenderCommand>();
            var desiredMap = new Dictionary<string, SceneElementSpec>();
            foreach (var item in desired) desiredMap[item.Key] = item;

            var toRemove = new List<string>();
            foreach (var kv in _current)
            {
                SceneElementSpec targetSpec;
                if (!desiredMap.TryGetValue(kv.Key, out targetSpec) || targetSpec.Kind != kv.Value.Kind)
                {
                    toRemove.Add(kv.Key);
                }
            }
            foreach (string key in toRemove)
            {
                commands.Add(new RenderCommand("remove", key));
                _current.Remove(key);
            }

            foreach (var spec in desired)
            {
                SceneElementSpec prev;
                if (!_current.TryGetValue(spec.Key, out prev))
                {
                    if (spec.Kind == "shape")
                    {
                        commands.Add(new RenderCommand("addShape", spec.Key,
                            spec.Props["shape"],
                            Convert.ToDouble(spec.Props["x"]),
                            Convert.ToDouble(spec.Props["y"]),
                            Convert.ToDouble(spec.Props["width"]),
                            Convert.ToDouble(spec.Props["height"]),
                            spec.Props["fill"].ToString(),
                            spec.Props["stroke"].ToString(),
                            Convert.ToDouble(spec.Props["strokeWidth"])));
                    }
                    else
                    {
                        commands.Add(new RenderCommand("addText", spec.Key,
                            spec.Props["text"].ToString(),
                            Convert.ToDouble(spec.Props["x"]),
                            Convert.ToDouble(spec.Props["y"]),
                            spec.Props["color"].ToString()));
                    }
                    _current[spec.Key] = spec;
                    continue;
                }

                if (!Equals(prev.Props["x"], spec.Props["x"]) || !Equals(prev.Props["y"], spec.Props["y"]))
                {
                    commands.Add(new RenderCommand("moveTo", spec.Key,
                        Convert.ToDouble(spec.Props["x"]),
                        Convert.ToDouble(spec.Props["y"])));
                }

                foreach (string prop in StringProps)
                {
                    object newVal;
                    if (spec.Props.TryGetValue(prop, out newVal))
                    {
                        object oldVal;
                        prev.Props.TryGetValue(prop, out oldVal);
                        if (!Equals(oldVal, newVal))
                        {
                            commands.Add(new RenderCommand("setStringProperty", spec.Key, prop, newVal.ToString()));
                        }
                    }
                }

                foreach (string prop in DoubleProps)
                {
                    object newVal;
                    if (spec.Props.TryGetValue(prop, out newVal))
                    {
                        object oldVal;
                        prev.Props.TryGetValue(prop, out oldVal);
                        if (!Equals(oldVal, newVal))
                        {
                            commands.Add(new RenderCommand("setDoubleProperty", spec.Key, prop, Convert.ToDouble(newVal)));
                        }
                    }
                }

                _current[spec.Key] = spec;
            }

            return commands;
        }
    }
}
