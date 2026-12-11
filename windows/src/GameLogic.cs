using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Web.Script.Serialization;

namespace LexiSiege
{
    public static class GameConfig
    {
        public const int DefaultPort = 5670;
        public const string StateIdle = "IDLE";
        public const string StateSoloBoss = "SOLO_BOSS";
        public const string StateDuel1v1 = "DUEL_1V1";
        public const string StateVocalTraining = "VOCAL_TRAINING";
        public const string StateGameOver = "GAME_OVER";

        public const int DefaultBossMaxHp = 300;
        public const int DefaultPlayerMaxHp = 100;
        public const int DefaultCastleMaxHp = 250;
        public const int DefaultBaseDamage = 15;
        public const int BossCounterDamage = 12;
        public const int VocalTargetWords = 15;
        public const double VocalMinConfidence = 0.50;
        public const int ShieldStreakStep = 3;
        public const int ShieldGain = 15;
        public const int MaxShield = 60;

        public const string BgIdle = "#EEF2F7";
        public const string BgSolo = "#F3EFFA";
        public const string Bg1v1 = "#EFF6FF";
        public const string BgVocal = "#ECFDF5";
        public const string BgGameOver = "#E2E8F0";
        public const string PanelBg = "#1E293B";
        public const string PanelBorder = "#334155";
        public const string TextPrimary = "#F8FAFC";
        public const string TextMuted = "#94A3B8";
        public const string P1Primary = "#38BDF8";
        public const string P2Primary = "#F87171";
        public const string BossPrimary = "#A855F7";
        public const string HpGood = "#22C55E";
        public const string HpWarn = "#F59E0B";
        public const string HpLow = "#EF4444";
        public const string ComboColor = "#FACC15";
    }

    public sealed class WordBankEngine
    {
        private static readonly string[] EasyWords = new[]
        {
            "arc", "roi", "tour", "mur", "feu", "lame", "fort", "clef",
            "pont", "bouc", "duc", "or", "fer", "vent", "roc", "nuit",
            "jour", "sort", "mage", "pas", "cri", "voie", "coup", "choc"
        };

        private static readonly string[] MediumWords = new[]
        {
            "chateau", "rempart", "bouclier", "chevalier", "catapulte", "forgeron",
            "dragon", "donjon", "bataille", "victoire", "bastion", "arbalete",
            "gardien", "couronne", "paladin", "citadelle", "etendard", "strategie",
            "reflexe", "clavier", "cadence", "precision", "eloquence", "flamme"
        };

        private static readonly string[] HardWords = new[]
        {
            "fortification", "architecture", "synchronisation", "interoperabilite",
            "concatenation", "decentralise", "incandescence", "invulnerabilite",
            "orchestrateur", "imperturbable", "transcendance", "conflagration",
            "imperissable", "articulation", "prononciation", "fluidification",
            "pulverisation", "magnificence", "irreprochable", "constellation"
        };

        private readonly Random _rng;
        private readonly Dictionary<string, string> _lastByPlayer = new Dictionary<string, string>();
        private readonly object _lock = new object();

        public WordBankEngine(int? seed = null)
        {
            _rng = seed.HasValue ? new Random(seed.Value) : new Random();
        }

        public static string[] GetAllWords()
        {
            var all = new List<string>(EasyWords.Length + MediumWords.Length + HardWords.Length);
            all.AddRange(EasyWords);
            all.AddRange(MediumWords);
            all.AddRange(HardWords);
            return all.ToArray();
        }

        public static string NormalizeDifficulty(string difficulty)
        {
            if (string.IsNullOrEmpty(difficulty)) return "medium";
            string d = difficulty.Trim().ToLowerInvariant();
            if (d == "easy" || d == "medium" || d == "hard") return d;
            return "medium";
        }

        public static string NormalizeWord(string text)
        {
            if (string.IsNullOrEmpty(text)) return "";
            string decomposed = text.Trim().ToLowerInvariant().Normalize(NormalizationForm.FormD);
            var sb = new StringBuilder(decomposed.Length);
            foreach (char ch in decomposed)
            {
                if (CharUnicodeInfo.GetUnicodeCategory(ch) != UnicodeCategory.NonSpacingMark)
                {
                    sb.Append(ch);
                }
            }
            return sb.ToString();
        }

        public static int ComputeWeight(string word, string difficulty)
        {
            string diff = NormalizeDifficulty(difficulty);
            int bonus = diff == "hard" ? 7 : (diff == "medium" ? 3 : 0);
            int w = (word.Length / 2) + bonus;
            return w < 1 ? 1 : w;
        }

        public void PickWord(string difficulty, string playerId, out string word, out int weight)
        {
            string diff = NormalizeDifficulty(difficulty);
            string[] source = diff == "easy" ? EasyWords : (diff == "hard" ? HardWords : MediumWords);
            string key = string.IsNullOrEmpty(playerId) ? "GLOBAL" : playerId;

            lock (_lock)
            {
                var pool = new List<string>(source);
                string prev;
                if (_lastByPlayer.TryGetValue(key, out prev) && pool.Count > 1)
                {
                    pool.Remove(prev);
                }
                word = pool[_rng.Next(pool.Count)];
                _lastByPlayer[key] = word;
                weight = ComputeWeight(word, diff);
            }
        }
    }

    public sealed class PlayerState
    {
        public string Id;
        public int Hp;
        public int MaxHp;
        public int Shield;
        public int Streak;
        public int BestStreak;
        public int WordsOk;
        public int Errors;
        public int CharsTyped;
        public long TotalTimeMs;
        public string TargetWord;
        public int WordWeight;
        public double ConfidenceSum;
        public string LastFeedback;

        public PlayerState(string id, int maxHp)
        {
            Id = id;
            Hp = maxHp;
            MaxHp = maxHp;
            TargetWord = "";
            WordWeight = 1;
            LastFeedback = "";
        }

        public double Wpm
        {
            get
            {
                if (TotalTimeMs <= 0 || CharsTyped <= 0) return 0.0;
                double minutes = TotalTimeMs / 60000.0;
                return Math.Round((CharsTyped / 5.0) / minutes, 1);
            }
        }

        public double Accuracy
        {
            get
            {
                int total = WordsOk + Errors;
                if (total == 0) return 100.0;
                return Math.Round(((double)WordsOk / total) * 100.0, 1);
            }
        }

        public Dictionary<string, object> ToMap()
        {
            var map = new Dictionary<string, object>();
            map["id"] = Id;
            map["hp"] = Hp;
            map["max_hp"] = MaxHp;
            map["shield"] = Shield;
            map["streak"] = Streak;
            map["combo"] = GameEngineCore.ComputeComboMultiplier(Streak);
            map["best_streak"] = BestStreak;
            map["words_ok"] = WordsOk;
            map["errors"] = Errors;
            map["wpm"] = Wpm;
            map["accuracy"] = Accuracy;
            map["target_word"] = TargetWord ?? "";
            map["last_feedback"] = LastFeedback ?? "";
            return map;
        }
    }

    public sealed class TurnOutcome
    {
        public bool Accepted;
        public string Announcement;
        public List<string> RequestNextFor = new List<string>();
        public bool Victory;
    }

    public sealed class GameEngineCore
    {
        private readonly WordBankEngine _fallbackBank = new WordBankEngine();
        private readonly JavaScriptSerializer _json = new JavaScriptSerializer();

        public int BaseDamage = GameConfig.DefaultBaseDamage;
        public string State = GameConfig.StateIdle;
        public string Mode = "solo";
        public string Difficulty = "medium";
        public string Winner = "";
        public string Banner = "En attente — choisissez un mode ou tapez !solo, !1v1, !vocal";
        public int BossHp = GameConfig.DefaultBossMaxHp;
        public int BossMaxHp = GameConfig.DefaultBossMaxHp;
        public int VocalGoal = GameConfig.VocalTargetWords;
        public PlayerState P1 = new PlayerState("P1", GameConfig.DefaultPlayerMaxHp);
        public PlayerState P2 = new PlayerState("P2", GameConfig.DefaultCastleMaxHp);

        public static int ComputeComboMultiplier(int streak)
        {
            if (streak >= 10) return 4;
            if (streak >= 5) return 3;
            if (streak >= 3) return 2;
            return 1;
        }

        public static void ParseWordPayload(string raw, out string word, out int elapsedMs)
        {
            word = "";
            elapsedMs = 1500;
            if (string.IsNullOrEmpty(raw)) return;
            string trimmed = raw.Trim();
            int sep = trimmed.IndexOf('|');
            if (sep < 0)
            {
                word = trimmed;
                return;
            }
            word = trimmed.Substring(0, sep).Trim();
            int parsed;
            if (int.TryParse(trimmed.Substring(sep + 1).Trim(), out parsed))
            {
                elapsedMs = Math.Max(100, parsed);
            }
        }

        public static void ParseVocalPayload(string raw, out string word, out double confidence, out int latencyMs)
        {
            word = "";
            confidence = 1.0;
            latencyMs = 1200;
            if (string.IsNullOrEmpty(raw)) return;
            string[] parts = raw.Split('|');
            if (parts.Length > 0) word = parts[0].Trim();
            double conf;
            if (parts.Length > 1 && double.TryParse(parts[1].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out conf))
            {
                confidence = Math.Max(0.0, Math.Min(1.0, conf));
            }
            int lat;
            if (parts.Length > 2 && int.TryParse(parts[2].Trim(), out lat))
            {
                latencyMs = Math.Max(100, lat);
            }
        }

        public static bool TryParseChatCommand(string message, out string cmd, out string difficulty)
        {
            cmd = "";
            difficulty = "medium";
            if (string.IsNullOrEmpty(message)) return false;
            string s = message.Trim();
            if (!s.StartsWith("!"))
            {
                int colon = s.IndexOf(':');
                if (colon >= 0 && colon + 1 < s.Length)
                {
                    s = s.Substring(colon + 1).Trim();
                }
            }
            if (!s.StartsWith("!")) return false;
            string[] tokens = s.Substring(1).ToLowerInvariant().Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
            if (tokens.Length == 0) return false;

            string rawCmd = tokens[0] == "1vs1" ? "1v1" : tokens[0];
            if (rawCmd != "solo" && rawCmd != "1v1" && rawCmd != "vocal" && rawCmd != "stop" && rawCmd != "reset" && rawCmd != "help")
            {
                return false;
            }
            cmd = rawCmd;
            if (tokens.Length > 1) difficulty = WordBankEngine.NormalizeDifficulty(tokens[1]);
            return true;
        }

        public TurnOutcome StartGame(string mode, string difficulty)
        {
            var outcome = new TurnOutcome();
            string normMode = (mode ?? "").Trim().ToLowerInvariant();
            if (normMode == "1vs1") normMode = "1v1";
            if (normMode != "solo" && normMode != "1v1" && normMode != "vocal")
            {
                outcome.Accepted = false;
                outcome.Announcement = "Mode inconnu '" + mode + "'. Utilisez solo, 1v1 ou vocal.";
                return outcome;
            }

            Mode = normMode;
            Difficulty = WordBankEngine.NormalizeDifficulty(difficulty);
            Winner = "";

            if (normMode == "solo")
            {
                State = GameConfig.StateSoloBoss;
                BossMaxHp = GameConfig.DefaultBossMaxHp;
                BossHp = GameConfig.DefaultBossMaxHp;
                P1 = new PlayerState("P1", GameConfig.DefaultPlayerMaxHp);
                Banner = "SOLO BOSS (" + Difficulty.ToUpperInvariant() + ") — Terrasser le Gardien !";
                outcome.RequestNextFor.Add("P1");
                outcome.Announcement = "Combat de Boss démarré (" + Difficulty + ") ! Frappez vite et sans faute.";
            }
            else if (normMode == "1v1")
            {
                State = GameConfig.StateDuel1v1;
                P1 = new PlayerState("P1", GameConfig.DefaultCastleMaxHp);
                P2 = new PlayerState("P2", GameConfig.DefaultCastleMaxHp);
                Banner = "DUEL 1VS1 (" + Difficulty.ToUpperInvariant() + ") — Détruisez le château ennemi !";
                outcome.RequestNextFor.Add("P1");
                outcome.RequestNextFor.Add("P2");
                outcome.Announcement = "Bataille de Châteaux lancée (" + Difficulty + ") ! Joueur 1 vs Joueur 2.";
            }
            else
            {
                State = GameConfig.StateVocalTraining;
                P1 = new PlayerState("P1", GameConfig.DefaultPlayerMaxHp);
                Banner = "MODE VOCAL (" + Difficulty.ToUpperInvariant() + ") — Prononcez " + VocalGoal + " mots !";
                outcome.RequestNextFor.Add("P1");
                outcome.Announcement = "Entraînement Vocal lancé (" + Difficulty + ") — objectif " + VocalGoal + " mots.";
            }

            foreach (string pid in outcome.RequestNextFor)
            {
                string w;
                int wt;
                _fallbackBank.PickWord(Difficulty, pid, out w, out wt);
                AssignWord(pid, w, wt);
            }
            outcome.Accepted = true;
            return outcome;
        }

        public TurnOutcome StopGame()
        {
            State = GameConfig.StateIdle;
            Winner = "";
            Banner = "Partie arrêtée — choisissez un mode ou tapez !solo, !1v1, !vocal";
            return new TurnOutcome { Accepted = true, Announcement = "Partie interrompue." };
        }

        public void AssignWord(string playerId, string word, int weight)
        {
            if (string.IsNullOrEmpty(word)) return;
            PlayerState p = playerId == "P2" ? P2 : (playerId == "P1" ? P1 : null);
            if (p != null)
            {
                p.TargetWord = word;
                p.WordWeight = Math.Max(1, weight);
            }
        }

        public TurnOutcome SubmitTyping(string playerId, string typedWord, int elapsedMs)
        {
            var outcome = new TurnOutcome();
            if (State != GameConfig.StateSoloBoss && State != GameConfig.StateDuel1v1) return outcome;
            if (string.IsNullOrEmpty(typedWord) || string.IsNullOrEmpty(typedWord.Trim())) return outcome;

            PlayerState player = playerId == "P1" ? P1 : (playerId == "P2" ? P2 : null);
            if (player == null || string.IsNullOrEmpty(player.TargetWord)) return outcome;

            string attempt = typedWord.Trim();
            if (!string.Equals(attempt, player.TargetWord, StringComparison.Ordinal))
            {
                return HandleTypingError(player, attempt);
            }

            player.Streak += 1;
            player.BestStreak = Math.Max(player.BestStreak, player.Streak);
            player.WordsOk += 1;
            player.CharsTyped += player.TargetWord.Length;
            player.TotalTimeMs += Math.Max(100, elapsedMs);

            int combo = ComputeComboMultiplier(player.Streak);
            int damage = BaseDamage * combo + player.WordWeight;

            if (State == GameConfig.StateSoloBoss)
            {
                return ApplySoloHit(player, damage, combo);
            }
            return ApplyDuelHit(player, damage, combo);
        }

        private TurnOutcome HandleTypingError(PlayerState player, string attempt)
        {
            var outcome = new TurnOutcome { Accepted = true };
            player.Streak = 0;
            player.Errors += 1;
            player.LastFeedback = "Erreur ('" + attempt + "')";

            if (State == GameConfig.StateSoloBoss)
            {
                player.Hp = Math.Max(0, player.Hp - GameConfig.BossCounterDamage);
                if (player.Hp == 0)
                {
                    State = GameConfig.StateGameOver;
                    Winner = "BOSS";
                    Banner = "DÉFAITE — Le Boss a submergé vos défenses !";
                    outcome.Announcement = "Défaite ! Le Boss remporte le combat.";
                    outcome.Victory = true;
                    return outcome;
                }
                outcome.Announcement = "Faute de frappe ! Combo brisé — le Boss contre-attaque (-" + GameConfig.BossCounterDamage + " PV).";
                return outcome;
            }

            outcome.Announcement = player.Id + " rate son mot : combo réinitialisé !";
            return outcome;
        }

        private TurnOutcome ApplySoloHit(PlayerState player, int damage, int combo)
        {
            var outcome = new TurnOutcome { Accepted = true };
            BossHp = Math.Max(0, BossHp - damage);
            player.LastFeedback = "-" + damage + " PV (x" + combo + ")";

            if (BossHp == 0)
            {
                State = GameConfig.StateGameOver;
                Winner = "P1";
                Banner = string.Format("VICTOIRE ! Boss vaincu ({0} WPM, {1}%)", player.Wpm, player.Accuracy);
                outcome.Announcement = string.Format("VICTOIRE ! Boss éliminé en {0} mots ({1} WPM) !", player.WordsOk, player.Wpm);
                outcome.Victory = true;
                return outcome;
            }

            string nextWord;
            int weight;
            _fallbackBank.PickWord(Difficulty, "P1", out nextWord, out weight);
            player.TargetWord = nextWord;
            player.WordWeight = weight;
            outcome.RequestNextFor.Add("P1");
            string comboNote = combo > 1 ? " COMBO x" + combo + " !" : "";
            outcome.Announcement = string.Format("Coup critique -{0} PV !{1} (Boss: {2}/{3})", damage, comboNote, BossHp, BossMaxHp);
            return outcome;
        }

        private TurnOutcome ApplyDuelHit(PlayerState attacker, int damage, int combo)
        {
            var outcome = new TurnOutcome { Accepted = true };
            PlayerState defender = attacker.Id == "P1" ? P2 : P1;

            int absorbed = Math.Min(defender.Shield, damage);
            defender.Shield -= absorbed;
            int hpDamage = damage - absorbed;
            defender.Hp = Math.Max(0, defender.Hp - hpDamage);

            string shieldMsg = "";
            if (attacker.Streak > 0 && attacker.Streak % GameConfig.ShieldStreakStep == 0)
            {
                attacker.Shield = Math.Min(GameConfig.MaxShield, attacker.Shield + GameConfig.ShieldGain);
                shieldMsg = " +Bouclier (" + attacker.Shield + ")";
            }
            attacker.LastFeedback = "-" + damage + " (" + combo + "x)" + shieldMsg;

            if (defender.Hp == 0)
            {
                State = GameConfig.StateGameOver;
                Winner = attacker.Id;
                Banner = string.Format("VICTOIRE {0} ! Château {1} détruit ({2} WPM)", attacker.Id, defender.Id, attacker.Wpm);
                outcome.Announcement = string.Format("FIN DU DUEL ! {0} détruit le château {1} ({2} WPM) !", attacker.Id, defender.Id, attacker.Wpm);
                outcome.Victory = true;
                return outcome;
            }

            string nextWord;
            int weight;
            _fallbackBank.PickWord(Difficulty, attacker.Id, out nextWord, out weight);
            attacker.TargetWord = nextWord;
            attacker.WordWeight = weight;
            outcome.RequestNextFor.Add(attacker.Id);
            outcome.Announcement = string.Format("{0} inflige {1} dégâts à {2} (x{3}){4}.", attacker.Id, damage, defender.Id, combo, shieldMsg);
            return outcome;
        }

        public TurnOutcome SubmitVocal(string spokenWord, double confidence, int latencyMs)
        {
            var outcome = new TurnOutcome();
            if (State != GameConfig.StateVocalTraining) return outcome;
            if (string.IsNullOrEmpty(spokenWord) || string.IsNullOrEmpty(P1.TargetWord)) return outcome;

            outcome.Accepted = true;
            if (confidence < GameConfig.VocalMinConfidence)
            {
                P1.Errors += 1;
                P1.Streak = 0;
                P1.LastFeedback = "Articulation faible (" + ((int)(confidence * 100)) + "%)";
                outcome.Announcement = "Prononciation trop floue — répétez clairement.";
                return outcome;
            }

            if (WordBankEngine.NormalizeWord(spokenWord) != WordBankEngine.NormalizeWord(P1.TargetWord))
            {
                P1.Errors += 1;
                P1.Streak = 0;
                P1.LastFeedback = "Entendu '" + spokenWord.Trim() + "'";
                outcome.Announcement = "Mot entendu '" + spokenWord.Trim() + "' != '" + P1.TargetWord + "'.";
                return outcome;
            }

            P1.Streak += 1;
            P1.BestStreak = Math.Max(P1.BestStreak, P1.Streak);
            P1.WordsOk += 1;
            P1.CharsTyped += P1.TargetWord.Length;
            P1.TotalTimeMs += Math.Max(100, latencyMs);
            P1.ConfidenceSum += confidence;
            double avgConf = Math.Round((P1.ConfidenceSum / P1.WordsOk) * 100.0, 1);
            P1.LastFeedback = "OK (" + ((int)(confidence * 100)) + "%)";

            if (P1.WordsOk >= VocalGoal)
            {
                State = GameConfig.StateGameOver;
                Winner = "P1";
                Banner = string.Format("ENTRAÎNEMENT TERMINÉ ! {0} WPM | Clarté moy. {1}%", P1.Wpm, avgConf);
                outcome.Announcement = string.Format("Bravo ! {0} mots prononcés ({1} WPM, clarté {2}%).", VocalGoal, P1.Wpm, avgConf);
                outcome.Victory = true;
                return outcome;
            }

            string nextWord;
            int weight;
            _fallbackBank.PickWord(Difficulty, "P1", out nextWord, out weight);
            P1.TargetWord = nextWord;
            P1.WordWeight = weight;
            outcome.RequestNextFor.Add("P1");
            outcome.Announcement = string.Format("Parfait ({0}/{1}) — clarté {2}% !", P1.WordsOk, VocalGoal, (int)(confidence * 100));
            return outcome;
        }

        public string PreferredBgColor()
        {
            if (State == GameConfig.StateSoloBoss) return GameConfig.BgSolo;
            if (State == GameConfig.StateDuel1v1) return GameConfig.Bg1v1;
            if (State == GameConfig.StateVocalTraining) return GameConfig.BgVocal;
            if (State == GameConfig.StateGameOver) return GameConfig.BgGameOver;
            return GameConfig.BgIdle;
        }

        public Dictionary<string, object> ToSnapshotMap()
        {
            double avgConf = P1.WordsOk > 0 && P1.ConfidenceSum > 0
                ? Math.Round((P1.ConfidenceSum / P1.WordsOk) * 100.0, 1)
                : 0.0;
            var snap = new Dictionary<string, object>();
            snap["state"] = State;
            snap["mode"] = Mode;
            snap["difficulty"] = Difficulty;
            snap["winner"] = Winner;
            snap["banner"] = Banner;
            snap["boss_hp"] = BossHp;
            snap["boss_max_hp"] = BossMaxHp;
            snap["vocal_goal"] = VocalGoal;
            snap["vocal_avg_confidence"] = avgConf;
            snap["p1"] = P1.ToMap();
            snap["p2"] = P2.ToMap();
            return snap;
        }

        public string ToSnapshotJson()
        {
            return _json.Serialize(ToSnapshotMap());
        }
    }
}
