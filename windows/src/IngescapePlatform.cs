using System;
using System.Collections.Generic;
using System.Threading;
using System.Web.Script.Serialization;
using Ingescape;

namespace LexiSiege
{
    public enum PlatformRole
    {
        HostFull,
        ClientP2Lan
    }

    public sealed class IngescapePlatform : IDisposable
    {
        private readonly object _logicLock = new object();
        private readonly object _renderLock = new object();
        private readonly JavaScriptSerializer _json = new JavaScriptSerializer();

        private readonly GameEngineCore _engine = new GameEngineCore();
        private readonly WordBankEngine _wordBank = new WordBankEngine();
        private readonly WhiteboardSceneDiff _sceneDiff = new WhiteboardSceneDiff();

        private readonly Dictionary<string, int> _elementIds = new Dictionary<string, int>();
        private readonly Dictionary<string, List<RenderCommand>> _pending = new Dictionary<string, List<RenderCommand>>();
        private readonly HashSet<string> _knownAgents = new HashSet<string>();

        private Agent _wordBankAgent;
        private Agent _rendererAgent;
        private Agent _p1Agent;
        private Agent _p2Agent;
        private Agent _voiceAgent;

        private Dictionary<string, object> _lastSnapshot = new Dictionary<string, object>();
        private int _wbWidth = 800;
        private int _wbHeight = 600;
        private string _lastBgApplied = "";
        private string _lastTitleApplied = "";
        private string _remoteWordP2 = "";
        private string _remoteStateP2 = GameConfig.StateIdle;

        private DateTime _p1WordStart = DateTime.UtcNow;
        private DateTime _p2WordStart = DateTime.UtcNow;
        private DateTime _voiceWordStart = DateTime.UtcNow;

        private bool _started;
        private bool _whiteboardOnline;
        private PlatformRole _role;

        public event Action<Dictionary<string, object>> SnapshotUpdated;
        public event Action<bool> WhiteboardStatusChanged;
        public event Action<string> LogEmitted;
        public event Action<string> RemoteP2TargetChanged;
        public event Action<string> RemoteP2StateChanged;

        public bool IsStarted { get { return _started; } }
        public bool IsWhiteboardOnline { get { return _whiteboardOnline; } }
        public PlatformRole Role { get { return _role; } }

        public Dictionary<string, object> CurrentSnapshot
        {
            get
            {
                lock (_logicLock)
                {
                    return _engine.ToSnapshotMap();
                }
            }
        }

        public static string[] ListDevices()
        {
            try
            {
                return Igs.NetDevicesList() ?? new string[0];
            }
            catch
            {
                return new string[0];
            }
        }

        public void Start(PlatformRole role, string deviceOrIp, int port)
        {
            if (_started) Stop();
            _role = role;
            _knownAgents.Clear();
            _whiteboardOnline = false;

            Igs.LogSetConsole(false);
            Igs.LogSetConsoleLevel(LogLevel.LogWarn);

            if (role == PlatformRole.HostFull)
            {
                SetupHostAgents();
            }
            else
            {
                SetupRemoteP2Agent();
            }

            Result res;
            if (string.IsNullOrEmpty(deviceOrIp) || deviceOrIp == "127.0.0.1")
            {
                res = Igs.StartWithIp("127.0.0.1", (uint)port);
                EmitLog("Démarrage Ingescape sur 127.0.0.1:" + port + " (" + res + ")");
            }
            else
            {
                res = Igs.StartWithDevice(deviceOrIp, (uint)port);
                EmitLog("Démarrage Ingescape sur '" + deviceOrIp + "':" + port + " (" + res + ")");
            }

            if (res != Result.Success)
            {
                throw new InvalidOperationException("Échec du démarrage Ingescape sur " + deviceOrIp + ":" + port);
            }

            _started = true;
            if (role == PlatformRole.HostFull)
            {
                PublishInitialSnapshot();
            }
        }

        public void Stop()
        {
            if (!_started) return;
            _started = false;
            _whiteboardOnline = false;
            try { Igs.Stop(); } catch { }
            _wordBankAgent = null;
            _rendererAgent = null;
            _p1Agent = null;
            _p2Agent = null;
            _voiceAgent = null;
            NotifyWbStatus(false);
            EmitLog("Plateforme Ingescape arrêtée.");
        }

        public void Dispose()
        {
            Stop();
        }

        private void SetupHostAgents()
        {
            // 1. GameEngine sur le contexte principal Igs
            Igs.AgentSetName("GameEngine");
            Igs.InputCreate("mode_command", IopValueType.String, "");
            Igs.InputCreate("p1_word_attempt", IopValueType.String, "");
            Igs.InputCreate("p2_word_attempt", IopValueType.String, "");
            Igs.InputCreate("vocal_word_recognized", IopValueType.String, "");
            Igs.InputCreate("chat_feedback", IopValueType.String, "");

            Igs.OutputCreate("game_state", IopValueType.String, GameConfig.StateIdle);
            Igs.OutputCreate("current_word_p1", IopValueType.String, "");
            Igs.OutputCreate("current_word_p2", IopValueType.String, "");
            Igs.OutputCreate("hud_snapshot_json", IopValueType.String, _engine.ToSnapshotJson());
            Igs.OutputCreate("wb_title", IopValueType.String, "LexiSiege Arena");
            Igs.OutputCreate("wb_bg_color", IopValueType.String, GameConfig.BgIdle);
            Igs.OutputCreate("wb_chat_msg", IopValueType.String, "");
            Igs.OutputCreate("wb_clear", IopValueType.Impulsion, null);
            Igs.OutputCreate("wb_labels_visible", IopValueType.Bool, false);

            Igs.AttributeCreate("difficulty", IopValueType.String, "medium");
            Igs.AttributeCreate("combo_threshold", IopValueType.Integer, 5);
            Igs.AttributeCreate("base_damage", IopValueType.Integer, GameConfig.DefaultBaseDamage);

            Igs.ObserveInput("mode_command", OnModeCommandInput, null);
            Igs.ObserveInput("p1_word_attempt", OnP1AttemptInput, null);
            Igs.ObserveInput("p2_word_attempt", OnP2AttemptInput, null);
            Igs.ObserveInput("vocal_word_recognized", OnVocalInput, null);
            Igs.ObserveInput("chat_feedback", OnChatFeedbackInput, null);
            Igs.ObserveAgentEvents(OnGameEngineAgentEvent, null);

            Igs.ServiceInit("start_game", OnSvcStartGame, null);
            Igs.ServiceArgAdd("start_game", "mode", IopValueType.String);
            Igs.ServiceArgAdd("start_game", "difficulty", IopValueType.String);

            Igs.ServiceInit("stop_game", OnSvcStopGame, null);

            Igs.ServiceInit("submit_word", OnSvcSubmitWord, null);
            Igs.ServiceArgAdd("submit_word", "player_id", IopValueType.String);
            Igs.ServiceArgAdd("submit_word", "typed_word", IopValueType.String);
            Igs.ServiceArgAdd("submit_word", "elapsed_ms", IopValueType.Integer);

            Igs.ServiceInit("word_assigned", OnSvcWordAssigned, null);
            Igs.ServiceArgAdd("word_assigned", "player_id", IopValueType.String);
            Igs.ServiceArgAdd("word_assigned", "word", IopValueType.String);
            Igs.ServiceArgAdd("word_assigned", "weight", IopValueType.Integer);

            Igs.MappingAdd("chat_feedback", "Whiteboard", "lastChatMessage");
            Igs.MappingAdd("p1_word_attempt", "Player1", "typed_word");
            Igs.MappingAdd("p2_word_attempt", "Player2", "typed_word");
            Igs.MappingAdd("vocal_word_recognized", "VoiceRecognizer", "recognized_word");

            // 2. WordBank
            _wordBankAgent = new Agent("WordBank", true);
            _wordBankAgent.InputCreate("difficulty", IopValueType.String, "medium");
            _wordBankAgent.InputCreate("next_word_trigger", IopValueType.Impulsion, null);
            _wordBankAgent.OutputCreate("next_word", IopValueType.String, "");
            _wordBankAgent.OutputCreate("word_weight", IopValueType.Integer, 1);
            _wordBankAgent.AttributeCreate("language", IopValueType.String, "fr");

            _wordBankAgent.ObserveInput("difficulty", (ag, iop, name, vt, val, d) =>
            {
                if (val != null) _wordBankAgent.AttributeSetString("language", "fr");
            }, null);

            _wordBankAgent.ObserveInput("next_word_trigger", (ag, iop, name, vt, val, d) =>
            {
                string w;
                int wt;
                _wordBank.PickWord(_wordBankAgent.InputString("difficulty"), "GLOBAL", out w, out wt);
                _wordBankAgent.OutputSetString("next_word", w);
                _wordBankAgent.OutputSetInt("word_weight", wt);
            }, null);

            _wordBankAgent.ServiceInit("request_word", (ag, sender, uuid, svc, args, token, d) =>
            {
                string pid = args != null && args.Count > 0 && args[0].Value != null ? args[0].Value.ToString() : "P1";
                string diff = args != null && args.Count > 1 && args[1].Value != null ? args[1].Value.ToString() : "medium";
                string w;
                int wt;
                _wordBank.PickWord(diff, pid, out w, out wt);
                ag.OutputSetString("next_word", w);
                ag.OutputSetInt("word_weight", wt);
                ag.ServiceCall(sender, "word_assigned", new object[] { pid, w, wt }, token ?? "");
            }, null);
            _wordBankAgent.ServiceArgAdd("request_word", "player_id", IopValueType.String);
            _wordBankAgent.ServiceArgAdd("request_word", "difficulty", IopValueType.String);
            _wordBankAgent.ServiceReplyAdd("request_word", "word_assigned");
            _wordBankAgent.ServiceReplyArgAdd("request_word", "word_assigned", "player_id", IopValueType.String);
            _wordBankAgent.ServiceReplyArgAdd("request_word", "word_assigned", "word", IopValueType.String);
            _wordBankAgent.ServiceReplyArgAdd("request_word", "word_assigned", "weight", IopValueType.Integer);

            // 3. WhiteboardRenderer
            _rendererAgent = new Agent("WhiteboardRenderer", true);
            _rendererAgent.InputCreate("hud_snapshot_json", IopValueType.String, "{}");
            _rendererAgent.InputCreate("wb_width", IopValueType.Integer, 800);
            _rendererAgent.InputCreate("wb_height", IopValueType.Integer, 600);
            _rendererAgent.InputCreate("wb_last_action", IopValueType.String, "");
            _rendererAgent.InputCreate("wb_ui_error", IopValueType.String, "");
            _rendererAgent.OutputCreate("render_status", IopValueType.String, "READY");

            _rendererAgent.ObserveInput("hud_snapshot_json", OnRendererSnapshot, null);
            _rendererAgent.ObserveInput("wb_width", (ag, iop, name, vt, val, d) =>
            {
                if (val != null)
                {
                    int w = Convert.ToInt32(val);
                    if (w > 0) { lock (_renderLock) _wbWidth = w; RenderCurrentScene(false); }
                }
            }, null);
            _rendererAgent.ObserveInput("wb_height", (ag, iop, name, vt, val, d) =>
            {
                if (val != null)
                {
                    int h = Convert.ToInt32(val);
                    if (h > 0) { lock (_renderLock) _wbHeight = h; RenderCurrentScene(false); }
                }
            }, null);
            _rendererAgent.ObserveInput("wb_ui_error", (ag, iop, name, vt, val, d) =>
            {
                string err = val != null ? val.ToString() : "";
                if (!string.IsNullOrEmpty(err))
                {
                    EmitLog("[Whiteboard ui_error] " + err);
                    ag.OutputSetString("render_status", "ERROR: " + err);
                }
            }, null);
            _rendererAgent.ObserveAgentEvents(OnRendererAgentEvent, null);

            _rendererAgent.ServiceInit("force_redraw", (ag, s, u, svc, a, t, d) => RenderCurrentScene(true), null);
            _rendererAgent.ServiceInit("capture_victory_snapshot", (ag, s, u, svc, a, t, d) =>
            {
                if (_whiteboardOnline) ag.ServiceCall("Whiteboard", "snapshot", null, "victory");
            }, null);
            _rendererAgent.ServiceInit("elementCreated", OnElementCreated, null);
            _rendererAgent.ServiceArgAdd("elementCreated", "elementId", IopValueType.Integer);
            _rendererAgent.ServiceInit("getWhiteboardSizeResult", (ag, s, u, svc, args, t, d) =>
            {
                if (args != null && args.Count >= 2)
                {
                    lock (_renderLock)
                    {
                        _wbWidth = Math.Max(560, Convert.ToInt32(args[0].Value));
                        _wbHeight = Math.Max(420, Convert.ToInt32(args[1].Value));
                    }
                    RenderCurrentScene(false);
                }
            }, null);
            _rendererAgent.ServiceArgAdd("getWhiteboardSizeResult", "width", IopValueType.Integer);
            _rendererAgent.ServiceArgAdd("getWhiteboardSizeResult", "height", IopValueType.Integer);
            _rendererAgent.ServiceInit("snapshotResult", (ag, s, u, svc, args, t, d) =>
            {
                EmitLog("[Whiteboard] Snapshot de victoire reçu.");
            }, null);
            _rendererAgent.ServiceArgAdd("snapshotResult", "base64Png", IopValueType.Data);
            _rendererAgent.ServiceInit("actionResult", (ag, s, u, svc, args, t, d) => { }, null);
            _rendererAgent.ServiceArgAdd("actionResult", "succeeded", IopValueType.Bool);

            _rendererAgent.MappingAdd("hud_snapshot_json", "GameEngine", "hud_snapshot_json");
            _rendererAgent.MappingAdd("wb_width", "Whiteboard", "whiteboardWidth");
            _rendererAgent.MappingAdd("wb_height", "Whiteboard", "whiteboardHeight");
            _rendererAgent.MappingAdd("wb_last_action", "Whiteboard", "lastAction");
            _rendererAgent.MappingAdd("wb_ui_error", "Whiteboard", "ui_error");

            // 4. Player1 & Player2
            _p1Agent = CreateTypingAgent("Player1", "P1", "Joueur 1", "current_word_p1");
            _p2Agent = CreateTypingAgent("Player2", "P2", "Joueur 2", "current_word_p2");

            // 5. VoiceRecognizer
            _voiceAgent = new Agent("VoiceRecognizer", true);
            _voiceAgent.InputCreate("target_word", IopValueType.String, "");
            _voiceAgent.InputCreate("game_state", IopValueType.String, GameConfig.StateIdle);
            _voiceAgent.OutputCreate("recognized_word", IopValueType.String, "");
            _voiceAgent.OutputCreate("speech_confidence", IopValueType.Double, 0.0);
            _voiceAgent.OutputCreate("speech_latency_ms", IopValueType.Integer, 0);
            _voiceAgent.AttributeCreate("language", IopValueType.String, "fr-FR");
            _voiceAgent.AttributeCreate("mock_mode", IopValueType.Bool, false);
            _voiceAgent.ObserveInput("target_word", (ag, iop, n, vt, val, d) => { _voiceWordStart = DateTime.UtcNow; }, null);
            _voiceAgent.MappingAdd("target_word", "GameEngine", "current_word_p1");
            _voiceAgent.MappingAdd("game_state", "GameEngine", "game_state");
        }

        private Agent CreateTypingAgent(string agentName, string playerId, string displayName, string wordOutput)
        {
            var ag = new Agent(agentName, true);
            ag.InputCreate("target_word", IopValueType.String, "");
            ag.InputCreate("game_state", IopValueType.String, GameConfig.StateIdle);
            ag.OutputCreate("typed_word", IopValueType.String, "");
            ag.OutputCreate("keystroke_error", IopValueType.Impulsion, null);
            ag.AttributeCreate("player_id", IopValueType.String, playerId);
            ag.AttributeCreate("player_name", IopValueType.String, displayName);
            ag.ObserveInput("target_word", (a, iop, n, vt, val, d) =>
            {
                if (playerId == "P1") _p1WordStart = DateTime.UtcNow;
                else _p2WordStart = DateTime.UtcNow;
            }, null);
            ag.MappingAdd("target_word", "GameEngine", wordOutput);
            ag.MappingAdd("game_state", "GameEngine", "game_state");
            return ag;
        }

        private void SetupRemoteP2Agent()
        {
            Igs.AgentSetName("Player2");
            Igs.InputCreate("target_word", IopValueType.String, "");
            Igs.InputCreate("game_state", IopValueType.String, GameConfig.StateIdle);
            Igs.OutputCreate("typed_word", IopValueType.String, "");
            Igs.OutputCreate("keystroke_error", IopValueType.Impulsion, null);
            Igs.AttributeCreate("player_id", IopValueType.String, "P2");
            Igs.AttributeCreate("player_name", IopValueType.String, "Joueur 2 (LAN)");

            Igs.ObserveInput("target_word", (iop, name, vt, val, d) =>
            {
                _p2WordStart = DateTime.UtcNow;
                _remoteWordP2 = val != null ? val.ToString() : "";
                var handler = RemoteP2TargetChanged;
                if (handler != null) handler(_remoteWordP2);
            }, null);

            Igs.ObserveInput("game_state", (iop, name, vt, val, d) =>
            {
                _remoteStateP2 = val != null ? val.ToString() : GameConfig.StateIdle;
                var handler = RemoteP2StateChanged;
                if (handler != null) handler(_remoteStateP2);
            }, null);

            Igs.MappingAdd("target_word", "GameEngine", "current_word_p2");
            Igs.MappingAdd("game_state", "GameEngine", "game_state");
        }

        private void PublishInitialSnapshot()
        {
            Dictionary<string, object> snap;
            lock (_logicLock)
            {
                snap = _engine.ToSnapshotMap();
                _lastSnapshot = snap;
            }
            Igs.OutputSetString("hud_snapshot_json", _json.Serialize(snap));
            var handler = SnapshotUpdated;
            if (handler != null) handler(snap);
        }

        public void StartGame(string mode, string difficulty)
        {
            if (!_started || _role != PlatformRole.HostFull) return;
            TurnOutcome res;
            lock (_logicLock)
            {
                res = _engine.StartGame(mode, difficulty);
            }
            if (res.Accepted)
            {
                PublishEngineState(res, true);
                EmitLog("Mode '" + mode + "' démarré (" + difficulty + ").");
            }
        }

        public void StopGame()
        {
            if (!_started || _role != PlatformRole.HostFull) return;
            TurnOutcome res;
            lock (_logicLock)
            {
                res = _engine.StopGame();
            }
            PublishEngineState(res, true);
            EmitLog("Partie arrêtée.");
        }

        public void SubmitPlayerWord(string playerId, string word)
        {
            if (!_started || string.IsNullOrEmpty(word)) return;
            string cleaned = word.Trim();
            if (string.IsNullOrEmpty(cleaned)) return;

            if (_role == PlatformRole.ClientP2Lan)
            {
                int elapsed = Math.Max(100, (int)(DateTime.UtcNow - _p2WordStart).TotalMilliseconds);
                Igs.OutputSetString("typed_word", cleaned + "|" + elapsed);
                return;
            }

            Agent ag = playerId == "P2" ? _p2Agent : _p1Agent;
            DateTime start = playerId == "P2" ? _p2WordStart : _p1WordStart;
            int ms = Math.Max(100, (int)(DateTime.UtcNow - start).TotalMilliseconds);
            if (ag != null)
            {
                ag.OutputSetString("typed_word", cleaned + "|" + ms);
            }
        }

        public void EmitKeystrokeError(string playerId)
        {
            if (!_started) return;
            if (_role == PlatformRole.ClientP2Lan)
            {
                Igs.OutputSetImpulsion("keystroke_error");
                return;
            }
            Agent ag = playerId == "P2" ? _p2Agent : _p1Agent;
            if (ag != null) ag.OutputSetImpulsion("keystroke_error");
        }

        public void SubmitVocalRecognition(string word, double confidence)
        {
            if (!_started || _role != PlatformRole.HostFull || _voiceAgent == null) return;
            string cleaned = (word ?? "").Trim();
            if (string.IsNullOrEmpty(cleaned)) return;
            int ms = Math.Max(100, (int)(DateTime.UtcNow - _voiceWordStart).TotalMilliseconds);
            _voiceAgent.OutputSetDouble("speech_confidence", confidence);
            _voiceAgent.OutputSetInt("speech_latency_ms", ms);
            _voiceAgent.OutputSetString("recognized_word",
                cleaned + "|" + confidence.ToString("0.00", System.Globalization.CultureInfo.InvariantCulture) + "|" + ms);
        }

        private void PublishEngineState(TurnOutcome res, bool resetBoard)
        {
            Dictionary<string, object> snap;
            string state, w1, w2, bg, title;
            string diff;
            lock (_logicLock)
            {
                state = _engine.State;
                w1 = _engine.P1.TargetWord ?? "";
                w2 = _engine.P2.TargetWord ?? "";
                bg = _engine.PreferredBgColor();
                title = "LexiSiege — " + state;
                diff = _engine.Difficulty;
                snap = _engine.ToSnapshotMap();
            }

            string json = _json.Serialize(snap);
            Igs.OutputSetString("game_state", state);
            Igs.OutputSetString("current_word_p1", w1);
            Igs.OutputSetString("current_word_p2", w2);
            Igs.OutputSetString("wb_bg_color", bg);
            Igs.OutputSetString("wb_title", title);
            Igs.OutputSetBool("wb_labels_visible", false);
            if (resetBoard) Igs.OutputSetImpulsion("wb_clear");

            if (!string.IsNullOrEmpty(res.Announcement))
            {
                snap["announcement"] = res.Announcement;
                json = _json.Serialize(snap);
                Igs.OutputSetString("wb_chat_msg", res.Announcement);
            }
            Igs.OutputSetString("hud_snapshot_json", json);

            if (res.RequestNextFor.Count > 0 && _knownAgents.Contains("WordBank"))
            {
                foreach (string pid in res.RequestNextFor)
                {
                    Igs.ServiceCall("WordBank", "request_word", new object[] { pid, diff }, pid);
                }
            }

            if (res.Victory && _whiteboardOnline && _rendererAgent != null)
            {
                _rendererAgent.ServiceCall("Whiteboard", "snapshot", null, "victory");
            }

            var handler = SnapshotUpdated;
            if (handler != null) handler(snap);
        }

        private void OnGameEngineAgentEvent(AgentEvent ev, string uuid, string name, object data, object myData)
        {
            if (ev == AgentEvent.AgentKnowsUs)
            {
                _knownAgents.Add(name);
                if (name == "Whiteboard")
                {
                    Igs.OutputSetString("wb_title", "LexiSiege Arena");
                    Igs.OutputSetString("wb_bg_color", _engine.PreferredBgColor());
                    Igs.OutputSetBool("wb_labels_visible", false);
                    Igs.OutputSetString("wb_chat_msg", "Bienvenue dans LexiSiege ! Commandes : !solo | !1v1 | !vocal | !stop");
                }
            }
            else if (ev == AgentEvent.AgentExited)
            {
                _knownAgents.Remove(name);
            }
        }

        private void OnModeCommandInput(IopType iop, string name, IopValueType vt, object val, object data)
        {
            string raw = val != null ? val.ToString().Trim() : "";
            if (string.IsNullOrEmpty(raw)) return;
            string[] parts = raw.ToLowerInvariant().Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
            if (parts[0] == "stop" || parts[0] == "reset") StopGame();
            else StartGame(parts[0], parts.Length > 1 ? parts[1] : "medium");
        }

        private void OnP1AttemptInput(IopType iop, string name, IopValueType vt, object val, object data)
        {
            HandleTyping("P1", val != null ? val.ToString() : "");
        }

        private void OnP2AttemptInput(IopType iop, string name, IopValueType vt, object val, object data)
        {
            HandleTyping("P2", val != null ? val.ToString() : "");
        }

        private void HandleTyping(string playerId, string raw)
        {
            if (string.IsNullOrEmpty(raw)) return;
            string word;
            int elapsed;
            GameEngineCore.ParseWordPayload(raw, out word, out elapsed);
            TurnOutcome res;
            lock (_logicLock)
            {
                res = _engine.SubmitTyping(playerId, word, elapsed);
            }
            if (res.Accepted)
            {
                PublishEngineState(res, false);
                if (!string.IsNullOrEmpty(res.Announcement)) EmitLog(res.Announcement);
            }
        }

        private void OnVocalInput(IopType iop, string name, IopValueType vt, object val, object data)
        {
            string raw = val != null ? val.ToString() : "";
            if (string.IsNullOrEmpty(raw)) return;
            string word;
            double conf;
            int lat;
            GameEngineCore.ParseVocalPayload(raw, out word, out conf, out lat);
            TurnOutcome res;
            lock (_logicLock)
            {
                res = _engine.SubmitVocal(word, conf, lat);
            }
            if (res.Accepted)
            {
                PublishEngineState(res, false);
                if (!string.IsNullOrEmpty(res.Announcement)) EmitLog(res.Announcement);
            }
        }

        private void OnChatFeedbackInput(IopType iop, string name, IopValueType vt, object val, object data)
        {
            string msg = val != null ? val.ToString() : "";
            string cmd, diff;
            if (!GameEngineCore.TryParseChatCommand(msg, out cmd, out diff)) return;
            if (cmd == "help")
            {
                if (_whiteboardOnline && _rendererAgent != null)
                {
                    _rendererAgent.ServiceCall("Whiteboard", "chatAs",
                        new object[] { "Arbitre", "Commandes : !solo [easy|medium|hard], !1v1, !vocal, !stop" }, "");
                }
            }
            else if (cmd == "stop" || cmd == "reset") StopGame();
            else StartGame(cmd, diff);
        }

        private void OnSvcStartGame(string sender, string uuid, string svc, List<ServiceArgument> args, string token, object d)
        {
            string mode = args != null && args.Count > 0 && args[0].Value != null ? args[0].Value.ToString() : "solo";
            string diff = args != null && args.Count > 1 && args[1].Value != null ? args[1].Value.ToString() : "medium";
            StartGame(mode, diff);
        }

        private void OnSvcStopGame(string sender, string uuid, string svc, List<ServiceArgument> args, string token, object d)
        {
            StopGame();
        }

        private void OnSvcSubmitWord(string sender, string uuid, string svc, List<ServiceArgument> args, string token, object d)
        {
            if (args == null || args.Count < 2) return;
            string pid = args[0].Value != null ? args[0].Value.ToString() : "P1";
            string word = args[1].Value != null ? args[1].Value.ToString() : "";
            int ms = args.Count > 2 && args[2].Value != null ? Convert.ToInt32(args[2].Value) : 1200;
            TurnOutcome res;
            lock (_logicLock)
            {
                res = _engine.SubmitTyping(pid, word, ms);
            }
            if (res.Accepted) PublishEngineState(res, false);
        }

        private void OnSvcWordAssigned(string sender, string uuid, string svc, List<ServiceArgument> args, string token, object d)
        {
            if (args == null || args.Count < 3) return;
            string pid = args[0].Value != null ? args[0].Value.ToString() : "P1";
            string word = args[1].Value != null ? args[1].Value.ToString() : "";
            int weight = args[2].Value != null ? Convert.ToInt32(args[2].Value) : 1;
            Dictionary<string, object> snap;
            lock (_logicLock)
            {
                _engine.AssignWord(pid, word, weight);
                snap = _engine.ToSnapshotMap();
            }
            if (pid == "P1") Igs.OutputSetString("current_word_p1", word);
            else if (pid == "P2") Igs.OutputSetString("current_word_p2", word);
            Igs.OutputSetString("hud_snapshot_json", _json.Serialize(snap));
            var handler = SnapshotUpdated;
            if (handler != null) handler(snap);
        }

        private void OnRendererAgentEvent(Agent ag, AgentEvent ev, string uuid, string name, object data, object myData)
        {
            if (name != "Whiteboard") return;
            if (ev == AgentEvent.AgentKnowsUs)
            {
                _whiteboardOnline = true;
                _lastBgApplied = "";
                _lastTitleApplied = "";
                ag.ServiceCall("Whiteboard", "hideLabels", null, "");
                ag.ServiceCall("Whiteboard", "getWhiteboardSize", null, "");
                ag.ServiceCall("Whiteboard", "chatAs", new object[] { "Arbitre", "Interface graphique connectée." }, "");
                NotifyWbStatus(true);
                EmitLog("Whiteboard détecté et connecté !");
                RenderCurrentScene(true);
            }
            else if (ev == AgentEvent.AgentExited)
            {
                _whiteboardOnline = false;
                NotifyWbStatus(false);
                EmitLog("Whiteboard déconnecté.");
            }
        }

        private void OnRendererSnapshot(Agent ag, IopType iop, string name, IopValueType vt, object val, object d)
        {
            string raw = val != null ? val.ToString() : "";
            if (string.IsNullOrEmpty(raw)) return;
            Dictionary<string, object> parsed;
            try
            {
                parsed = _json.Deserialize<Dictionary<string, object>>(raw);
            }
            catch
            {
                return;
            }
            if (parsed == null) return;

            bool stateChanged;
            string announcement = null;
            lock (_renderLock)
            {
                object prevState = null;
                object nextState = null;
                object annObj = null;
                _lastSnapshot.TryGetValue("state", out prevState);
                parsed.TryGetValue("state", out nextState);
                parsed.TryGetValue("announcement", out annObj);
                announcement = annObj != null ? annObj.ToString() : null;
                stateChanged = !Equals(prevState, nextState);
                _lastSnapshot = parsed;
            }
            RenderCurrentScene(stateChanged, announcement);
        }

        private void RenderCurrentScene(bool fullReset, string announcement = null)
        {
            if (!_whiteboardOnline || _rendererAgent == null) return;
            List<RenderCommand> cmds;
            string bgToApply = null;
            string titleToApply = null;

            lock (_renderLock)
            {
                if (fullReset)
                {
                    _sceneDiff.Reset();
                    _elementIds.Clear();
                    _pending.Clear();
                    _rendererAgent.ServiceCall("Whiteboard", "clear", null, "");
                    _rendererAgent.ServiceCall("Whiteboard", "hideLabels", null, "");
                }

                string state = _lastSnapshot.ContainsKey("state") && _lastSnapshot["state"] != null
                    ? _lastSnapshot["state"].ToString()
                    : GameConfig.StateIdle;
                string bg = state == GameConfig.StateSoloBoss ? GameConfig.BgSolo
                    : state == GameConfig.StateVocalTraining ? GameConfig.BgVocal
                    : state == GameConfig.StateDuel1v1 ? GameConfig.Bg1v1
                    : state == GameConfig.StateGameOver ? GameConfig.BgGameOver
                    : GameConfig.BgIdle;
                string title = "LexiSiege — " + state;

                if (bg != _lastBgApplied) { bgToApply = bg; _lastBgApplied = bg; }
                if (title != _lastTitleApplied) { titleToApply = title; _lastTitleApplied = title; }

                var desired = WhiteboardSceneDiff.BuildLayout(_lastSnapshot, _wbWidth, _wbHeight);
                cmds = _sceneDiff.Diff(desired);
            }

            if (bgToApply != null) _rendererAgent.ServiceCall("Whiteboard", "setBackgroundColor", new object[] { bgToApply }, "");
            if (titleToApply != null) _rendererAgent.ServiceCall("Whiteboard", "setTitle", new object[] { titleToApply }, "");

            _rendererAgent.OutputSetString("render_status", "RENDERING");
            foreach (var cmd in cmds) DispatchRenderCommand(cmd);
            if (!string.IsNullOrEmpty(announcement))
            {
                _rendererAgent.ServiceCall("Whiteboard", "chatAs", new object[] { "Arbitre", announcement }, "");
            }
            _rendererAgent.OutputSetString("render_status", "READY");
        }

        private void DispatchRenderCommand(RenderCommand cmd)
        {
            if (_rendererAgent == null) return;
            if (cmd.Op == "addShape" || cmd.Op == "addText")
            {
                _rendererAgent.ServiceCall("Whiteboard", cmd.Op, cmd.Args, cmd.Key);
                return;
            }

            int elemId;
            lock (_renderLock)
            {
                if (!_elementIds.TryGetValue(cmd.Key, out elemId))
                {
                    List<RenderCommand> queue;
                    if (!_pending.TryGetValue(cmd.Key, out queue))
                    {
                        queue = new List<RenderCommand>();
                        _pending[cmd.Key] = queue;
                    }
                    queue.Add(cmd);
                    return;
                }
            }

            var callArgs = new object[cmd.Args.Length + 1];
            callArgs[0] = elemId;
            Array.Copy(cmd.Args, 0, callArgs, 1, cmd.Args.Length);
            _rendererAgent.ServiceCall("Whiteboard", cmd.Op, callArgs, cmd.Key);

            if (cmd.Op == "remove")
            {
                lock (_renderLock) { _elementIds.Remove(cmd.Key); }
            }
        }

        private void OnElementCreated(Agent ag, string sender, string uuid, string svc, List<ServiceArgument> args, string token, object d)
        {
            if (args == null || args.Count == 0 || string.IsNullOrEmpty(token)) return;
            int elemId;
            try { elemId = Convert.ToInt32(args[0].Value); } catch { return; }

            List<RenderCommand> queued = null;
            lock (_renderLock)
            {
                _elementIds[token] = elemId;
                if (_pending.TryGetValue(token, out queued))
                {
                    _pending.Remove(token);
                }
            }
            if (queued != null)
            {
                foreach (var cmd in queued) DispatchRenderCommand(cmd);
            }
        }

        private void NotifyWbStatus(bool online)
        {
            var handler = WhiteboardStatusChanged;
            if (handler != null) handler(online);
        }

        private void EmitLog(string msg)
        {
            var handler = LogEmitted;
            if (handler != null) handler(msg);
        }
    }
}
