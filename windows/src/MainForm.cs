using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Windows.Forms;

namespace LexiSiege
{
    public sealed class MainForm : Form
    {
        private readonly IngescapePlatform _platform = new IngescapePlatform();
        private readonly VoiceController _voice = new VoiceController();

        private ComboBox _roleCombo;
        private ComboBox _deviceCombo;
        private NumericUpDown _portInput;
        private Button _connectBtn;
        private Button _wbLaunchBtn;
        private Button _circleLaunchBtn;
        private Button _p2WindowBtn;
        private Label _wbStatusLabel;

        private ComboBox _difficultyCombo;
        private Button _soloBtn;
        private Button _duelBtn;
        private Button _vocalBtn;
        private Button _stopBtn;

        private Label _bannerLabel;
        private Label _arenaSummaryLabel;
        private ProgressBar _bossOrP1Bar;
        private ProgressBar _p2Bar;
        private Label _p2BarLabel;

        private GroupBox _p1Box;
        private Label _p1TargetLabel;
        private TextBox _p1Input;
        private Label _p1StatsLabel;

        private GroupBox _p2Box;
        private Label _p2TargetLabel;
        private TextBox _p2Input;
        private Label _p2StatsLabel;

        private GroupBox _vocalBox;
        private Label _vocalTargetLabel;
        private Label _vocalStatusLabel;
        private TextBox _vocalSimInput;
        private Button _vocalSimBtn;
        private Button _vocalMicBtn;

        private ListBox _logList;

        private string _p1Target = "";
        private string _p2Target = "";
        private string _currentState = GameConfig.StateIdle;
        private string _currentMode = "solo";
        private bool _updatingText;
        private bool _p1Errored;
        private bool _p2Errored;

        public MainForm(bool startAsClientP2, string preferredDevice, int preferredPort)
        {
            InitializeLayout();
            PopulateNetworkDevices(preferredDevice);
            _portInput.Value = Math.Max(1024, Math.Min(65535, preferredPort));
            _roleCombo.SelectedIndex = startAsClientP2 ? 1 : 0;

            _platform.SnapshotUpdated += OnSnapshotUpdated;
            _platform.WhiteboardStatusChanged += OnWhiteboardStatusChanged;
            _platform.LogEmitted += AppendLog;
            _platform.RemoteP2TargetChanged += OnRemoteP2TargetChanged;
            _platform.RemoteP2StateChanged += OnRemoteP2StateChanged;
            _voice.WordRecognized += OnVoiceRecognized;

            Shown += delegate
            {
                ConnectPlatform();
                if (!startAsClientP2)
                {
                    EnsureWhiteboardRunning(false);
                }
            };
        }

        private void InitializeLayout()
        {
            Text = "LexiSiege — Arena Ingescape v4";
            ClientSize = new Size(920, 680);
            MinimumSize = new Size(840, 620);
            BackColor = ColorTranslator.FromHtml(GameConfig.BgIdle);
            ForeColor = ColorTranslator.FromHtml(GameConfig.TextPrimary);
            Font = new Font("Segoe UI", 9.5f);
            StartPosition = FormStartPosition.CenterScreen;

            // 1. Barre réseau / connexion
            var topPanel = new Panel
            {
                Dock = DockStyle.Top,
                Height = 52,
                BackColor = ColorTranslator.FromHtml("#111827"),
                Padding = new Padding(10, 10, 10, 8)
            };

            var lblRole = new Label { Text = "Rôle :", AutoSize = true, Left = 8, Top = 16, ForeColor = Color.LightSlateGray };
            _roleCombo = new ComboBox { Left = 48, Top = 12, Width = 132, DropDownStyle = ComboBoxStyle.DropDownList };
            _roleCombo.Items.AddRange(new object[] { "Hôte complet", "Client J2 (LAN)" });

            var lblDev = new Label { Text = "Réseau :", AutoSize = true, Left = 186, Top = 16, ForeColor = Color.LightSlateGray };
            _deviceCombo = new ComboBox { Left = 240, Top = 12, Width = 168, DropDownStyle = ComboBoxStyle.DropDownList };

            var lblPort = new Label { Text = "Port :", AutoSize = true, Left = 414, Top = 16, ForeColor = Color.LightSlateGray };
            _portInput = new NumericUpDown { Left = 452, Top = 12, Width = 62, Minimum = 1024, Maximum = 65535, Value = 5670 };

            _connectBtn = MakeButton("Reconnecter", 520, 10, 92, 28, "#2563EB");
            _connectBtn.Click += delegate { ConnectPlatform(); };

            _wbLaunchBtn = MakeButton("Whiteboard", 618, 10, 88, 28, "#0F766E");
            _wbLaunchBtn.Click += delegate { EnsureWhiteboardRunning(true); };

            _circleLaunchBtn = MakeButton("Circle v4", 712, 10, 78, 28, "#EA580C");
            _circleLaunchBtn.Click += delegate { LaunchIngescapeCircle(); };

            _wbStatusLabel = new Label
            {
                Text = "WB : En attente",
                Left = 796,
                Top = 15,
                Width = 118,
                ForeColor = ColorTranslator.FromHtml(GameConfig.HpWarn),
                Font = new Font("Segoe UI", 9f, FontStyle.Bold)
            };

            topPanel.Controls.AddRange(new Control[]
            {
                lblRole, _roleCombo, lblDev, _deviceCombo, lblPort, _portInput,
                _connectBtn, _wbLaunchBtn, _circleLaunchBtn, _wbStatusLabel
            });

            // 2. Barre modes de jeu
            var modePanel = new Panel
            {
                Dock = DockStyle.Top,
                Height = 54,
                BackColor = ColorTranslator.FromHtml("#1E293B"),
                Padding = new Padding(10)
            };

            var lblDiff = new Label { Text = "Difficulté :", AutoSize = true, Left = 10, Top = 18, ForeColor = Color.LightSlateGray };
            _difficultyCombo = new ComboBox { Left = 82, Top = 14, Width = 100, DropDownStyle = ComboBoxStyle.DropDownList };
            _difficultyCombo.Items.AddRange(new object[] { "easy", "medium", "hard" });
            _difficultyCombo.SelectedIndex = 1;

            _soloBtn = MakeButton("Solo (Boss)", 194, 11, 130, 32, "#7E22CE");
            _soloBtn.Click += delegate { StartMode("solo"); };

            _duelBtn = MakeButton("1vs1 (Châteaux)", 332, 11, 140, 32, "#0284C7");
            _duelBtn.Click += delegate { StartMode("1v1"); };

            _vocalBtn = MakeButton("Vocal (Oral)", 480, 11, 125, 32, "#059669");
            _vocalBtn.Click += delegate { StartMode("vocal"); };

            _stopBtn = MakeButton("Arrêter", 613, 11, 90, 32, "#DC2626");
            _stopBtn.Click += delegate { _platform.StopGame(); _voice.Stop(); };

            _p2WindowBtn = MakeButton("+ Fenêtre J2", 772, 11, 130, 32, "#334155");
            _p2WindowBtn.Click += delegate { LaunchSecondPlayerWindow(); };

            modePanel.Controls.AddRange(new Control[]
            {
                lblDiff, _difficultyCombo, _soloBtn, _duelBtn, _vocalBtn, _stopBtn, _p2WindowBtn
            });

            // 3. Bannière et jauges d'arène
            var hudPanel = new Panel
            {
                Dock = DockStyle.Top,
                Height = 105,
                BackColor = ColorTranslator.FromHtml(GameConfig.BgIdle),
                Padding = new Padding(14, 8, 14, 4)
            };

            _bannerLabel = new Label
            {
                Text = "En attente — choisissez un mode de jeu",
                Left = 14,
                Top = 10,
                Width = 885,
                Height = 28,
                Font = new Font("Segoe UI", 12f, FontStyle.Bold),
                ForeColor = ColorTranslator.FromHtml(GameConfig.ComboColor)
            };

            _arenaSummaryLabel = new Label
            {
                Text = "Boss / Château J1",
                Left = 14,
                Top = 42,
                Width = 430,
                ForeColor = ColorTranslator.FromHtml(GameConfig.TextPrimary)
            };

            _bossOrP1Bar = new ProgressBar { Left = 14, Top = 64, Width = 430, Height = 22, Maximum = 300, Value = 300 };

            _p2BarLabel = new Label
            {
                Text = "Château J2",
                Left = 468,
                Top = 42,
                Width = 430,
                ForeColor = ColorTranslator.FromHtml(GameConfig.P2Primary),
                Visible = false
            };

            _p2Bar = new ProgressBar { Left = 468, Top = 64, Width = 430, Height = 22, Maximum = 250, Value = 250, Visible = false };

            hudPanel.Controls.AddRange(new Control[]
            {
                _bannerLabel, _arenaSummaryLabel, _bossOrP1Bar, _p2BarLabel, _p2Bar
            });

            // 4. Zone centrale (Frappe P1, P2, Vocal)
            var centerPanel = new Panel
            {
                Dock = DockStyle.Fill,
                Padding = new Padding(14, 4, 14, 6)
            };

            _p1Box = CreatePlayerGroup("Joueur 1", GameConfig.P1Primary, 14, 6, 435, 220,
                out _p1TargetLabel, out _p1Input, out _p1StatsLabel);
            _p1Input.TextChanged += delegate { OnPlayerTextChanged("P1", _p1Input, _p1Target, ref _p1Errored); };
            _p1Input.KeyDown += delegate(object s, KeyEventArgs e)
            {
                if (e.KeyCode == Keys.Enter)
                {
                    e.SuppressKeyPress = true;
                    ForceSubmit("P1", _p1Input);
                }
            };

            _p2Box = CreatePlayerGroup("Joueur 2 (Duel 1vs1)", GameConfig.P2Primary, 468, 6, 435, 220,
                out _p2TargetLabel, out _p2Input, out _p2StatsLabel);
            _p2Input.TextChanged += delegate { OnPlayerTextChanged("P2", _p2Input, _p2Target, ref _p2Errored); };
            _p2Input.KeyDown += delegate(object s, KeyEventArgs e)
            {
                if (e.KeyCode == Keys.Enter)
                {
                    e.SuppressKeyPress = true;
                    ForceSubmit("P2", _p2Input);
                }
            };

            _vocalBox = new GroupBox
            {
                Text = "Mode Vocal — Entraînement à l'Oral",
                Left = 14,
                Top = 6,
                Width = 888,
                Height = 220,
                ForeColor = ColorTranslator.FromHtml(GameConfig.HpGood),
                Font = new Font("Segoe UI", 10f, FontStyle.Bold),
                Visible = false
            };

            _vocalTargetLabel = new Label
            {
                Text = "Mot à prononcer : —",
                Left = 20,
                Top = 34,
                Width = 840,
                Height = 44,
                Font = new Font("Consolas", 22f, FontStyle.Bold),
                ForeColor = Color.White
            };

            _vocalStatusLabel = new Label
            {
                Text = _voice.StatusMessage,
                Left = 20,
                Top = 86,
                Width = 650,
                Height = 24,
                Font = new Font("Segoe UI", 9.5f),
                ForeColor = Color.LightGray
            };

            _vocalMicBtn = MakeButton("Relancer Micro", 690, 82, 170, 30, "#059669");
            _vocalMicBtn.Click += delegate
            {
                _voice.TryStart();
                _vocalStatusLabel.Text = _voice.StatusMessage;
            };

            var lblSim = new Label
            {
                Text = "Mode simulation (sans micro) :",
                Left = 20,
                Top = 132,
                AutoSize = true,
                Font = new Font("Segoe UI", 9.5f),
                ForeColor = Color.LightSlateGray
            };
            _vocalSimInput = new TextBox
            {
                Left = 220,
                Top = 128,
                Width = 440,
                Font = new Font("Consolas", 14f)
            };
            _vocalSimInput.KeyDown += delegate(object s, KeyEventArgs e)
            {
                if (e.KeyCode == Keys.Enter)
                {
                    e.SuppressKeyPress = true;
                    SubmitSimulatedVoice();
                }
            };
            _vocalSimBtn = MakeButton("Prononcer (Simuler)", 676, 127, 184, 34, "#0284C7");
            _vocalSimBtn.Click += delegate { SubmitSimulatedVoice(); };

            _vocalBox.Controls.AddRange(new Control[]
            {
                _vocalTargetLabel, _vocalStatusLabel, _vocalMicBtn, lblSim, _vocalSimInput, _vocalSimBtn
            });

            centerPanel.Controls.AddRange(new Control[] { _p1Box, _p2Box, _vocalBox });

            // 5. Journal compact
            _logList = new ListBox
            {
                Dock = DockStyle.Bottom,
                Height = 140,
                BackColor = ColorTranslator.FromHtml("#0B1120"),
                ForeColor = ColorTranslator.FromHtml("#CBD5E1"),
                BorderStyle = BorderStyle.FixedSingle,
                Font = new Font("Consolas", 9f)
            };

            Controls.Add(centerPanel);
            Controls.Add(hudPanel);
            Controls.Add(modePanel);
            Controls.Add(topPanel);
            Controls.Add(_logList);
        }

        private GroupBox CreatePlayerGroup(
            string title, string hexAccent, int left, int top, int width, int height,
            out Label targetLbl, out TextBox inputBox, out Label statsLbl)
        {
            var box = new GroupBox
            {
                Text = title,
                Left = left,
                Top = top,
                Width = width,
                Height = height,
                ForeColor = ColorTranslator.FromHtml(hexAccent),
                Font = new Font("Segoe UI", 10f, FontStyle.Bold)
            };

            targetLbl = new Label
            {
                Text = "En attente...",
                Left = 16,
                Top = 34,
                Width = width - 32,
                Height = 46,
                Font = new Font("Consolas", 21f, FontStyle.Bold),
                ForeColor = Color.White,
                TextAlign = ContentAlignment.MiddleCenter
            };

            inputBox = new TextBox
            {
                Left = 24,
                Top = 94,
                Width = width - 48,
                Font = new Font("Consolas", 18f),
                TextAlign = HorizontalAlignment.Center,
                BackColor = ColorTranslator.FromHtml("#0F172A"),
                ForeColor = Color.White
            };

            statsLbl = new Label
            {
                Text = "Combo x1 | 0 WPM | Précision 100%",
                Left = 16,
                Top = 152,
                Width = width - 32,
                Height = 44,
                Font = new Font("Segoe UI", 9.5f),
                ForeColor = ColorTranslator.FromHtml(GameConfig.TextMuted),
                TextAlign = ContentAlignment.MiddleCenter
            };

            box.Controls.AddRange(new Control[] { targetLbl, inputBox, statsLbl });
            return box;
        }

        private static Button MakeButton(string text, int left, int top, int width, int height, string hexBg)
        {
            return new Button
            {
                Text = text,
                Left = left,
                Top = top,
                Width = width,
                Height = height,
                FlatStyle = FlatStyle.Flat,
                BackColor = ColorTranslator.FromHtml(hexBg),
                ForeColor = Color.White,
                Font = new Font("Segoe UI", 9f, FontStyle.Bold),
                Cursor = Cursors.Hand
            };
        }

        private static int ScoreDevice(string devName)
        {
            string low = (devName ?? "").ToLowerInvariant();
            if (low.Contains("loopback") || low == "lo")
            {
                return 100;
            }
            if (low.Contains("wi-fi") || low.Contains("wifi") || low.Contains("wlan") || low.Contains("ethernet"))
            {
                return 80;
            }
            if (low.Contains("vmware") || low.Contains("vmnet") || low.Contains("virtual") ||
                low.Contains("vethernet") || low.Contains("hyper-v") || low.Contains("bluetooth"))
            {
                return 10;
            }
            return 50;
        }

        private void PopulateNetworkDevices(string preferred)
        {
            _deviceCombo.Items.Clear();
            string[] devs = IngescapePlatform.ListDevices();
            int bestIdx = -1;
            int bestScore = -1;
            for (int i = 0; i < devs.Length; i++)
            {
                _deviceCombo.Items.Add(devs[i]);
                if (!string.IsNullOrEmpty(preferred) && devs[i] == preferred)
                {
                    bestIdx = i;
                    bestScore = int.MaxValue;
                }
                else
                {
                    int score = ScoreDevice(devs[i]);
                    if (score > bestScore)
                    {
                        bestScore = score;
                        bestIdx = i;
                    }
                }
            }
            _deviceCombo.Items.Add("127.0.0.1");
            if (bestIdx >= 0) _deviceCombo.SelectedIndex = bestIdx;
            else _deviceCombo.SelectedIndex = 0;
        }

        private void ConnectPlatform()
        {
            PlatformRole role = _roleCombo.SelectedIndex == 1 ? PlatformRole.ClientP2Lan : PlatformRole.HostFull;
            string dev = _deviceCombo.SelectedItem != null ? _deviceCombo.SelectedItem.ToString() : "127.0.0.1";
            int port = (int)_portInput.Value;

            try
            {
                _platform.Start(role, dev, port);
                bool isHost = role == PlatformRole.HostFull;
                _soloBtn.Enabled = isHost;
                _duelBtn.Enabled = isHost;
                _vocalBtn.Enabled = isHost;
                _stopBtn.Enabled = isHost;
                _difficultyCombo.Enabled = isHost;
                AppendLog(string.Format("Circle v4 : sélectionnez '{0}' | port {1} puis activez le bouton CONNECT en haut à droite.", dev, port));
                UpdateVisiblePanels();
                if (isHost) _p1Input.Focus();
                else _p2Input.Focus();
            }
            catch (Exception ex)
            {
                MessageBox.Show(this, ex.Message, "Erreur réseau Ingescape", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        private void StartMode(string mode)
        {
            string diff = _difficultyCombo.SelectedItem != null ? _difficultyCombo.SelectedItem.ToString() : "medium";
            if (mode == "vocal")
            {
                _voice.TryStart();
                _vocalStatusLabel.Text = _voice.StatusMessage;
            }
            else
            {
                _voice.Stop();
            }
            _platform.StartGame(mode, diff);
        }

        private void OnPlayerTextChanged(string playerId, TextBox box, string target, ref bool errored)
        {
            if (_updatingText) return;
            if (string.IsNullOrEmpty(target) || (_currentState != GameConfig.StateSoloBoss && _currentState != GameConfig.StateDuel1v1))
            {
                return;
            }

            string typed = box.Text;
            if (string.IsNullOrEmpty(typed))
            {
                box.ForeColor = Color.White;
                errored = false;
                return;
            }

            if (target.StartsWith(typed, StringComparison.Ordinal))
            {
                box.ForeColor = ColorTranslator.FromHtml("#4ADE80");
                errored = false;
                if (typed == target)
                {
                    _updatingText = true;
                    box.Text = "";
                    _updatingText = false;
                    _platform.SubmitPlayerWord(playerId, typed);
                }
            }
            else
            {
                box.ForeColor = ColorTranslator.FromHtml("#F87171");
                if (!errored)
                {
                    errored = true;
                    _platform.EmitKeystrokeError(playerId);
                }
            }
        }

        private void ForceSubmit(string playerId, TextBox box)
        {
            string typed = box.Text.Trim();
            if (string.IsNullOrEmpty(typed)) return;
            _updatingText = true;
            box.Text = "";
            _updatingText = false;
            _platform.SubmitPlayerWord(playerId, typed);
        }

        private void SubmitSimulatedVoice()
        {
            string spoken = _vocalSimInput.Text.Trim();
            if (string.IsNullOrEmpty(spoken)) return;
            _vocalSimInput.Text = "";
            _platform.SubmitVocalRecognition(spoken, 0.95);
        }

        private void OnVoiceRecognized(string word, double confidence)
        {
            if (IsDisposed) return;
            BeginInvoke(new Action(delegate
            {
                _platform.SubmitVocalRecognition(word, confidence);
            }));
        }

        private void OnRemoteP2TargetChanged(string word)
        {
            if (IsDisposed) return;
            BeginInvoke(new Action(delegate
            {
                _p2Target = word ?? "";
                _p2TargetLabel.Text = string.IsNullOrEmpty(_p2Target) ? "En attente..." : _p2Target;
                _updatingText = true;
                _p2Input.Text = "";
                _updatingText = false;
                _p2Errored = false;
                _p2Input.Focus();
            }));
        }

        private void OnRemoteP2StateChanged(string state)
        {
            if (IsDisposed) return;
            BeginInvoke(new Action(delegate
            {
                _currentState = state ?? GameConfig.StateIdle;
                _bannerLabel.Text = "Client Joueur 2 (LAN) — État : " + _currentState;
                UpdateVisiblePanels();
            }));
        }

        private void OnWhiteboardStatusChanged(bool online)
        {
            if (IsDisposed) return;
            BeginInvoke(new Action(delegate
            {
                _wbStatusLabel.Text = online ? "WB : Connecté" : "WB : En attente";
                _wbStatusLabel.ForeColor = ColorTranslator.FromHtml(online ? GameConfig.HpGood : GameConfig.HpWarn);
            }));
        }

        private void OnSnapshotUpdated(Dictionary<string, object> snap)
        {
            if (IsDisposed) return;
            BeginInvoke(new Action(delegate
            {
                ApplySnapshotToUi(snap);
            }));
        }

        private void ApplySnapshotToUi(Dictionary<string, object> snap)
        {
            if (snap == null) return;
            _currentState = ReadStr(snap, "state", GameConfig.StateIdle);
            _currentMode = ReadStr(snap, "mode", "solo");
            _bannerLabel.Text = ReadStr(snap, "banner", "LexiSiege");

            var p1 = snap.ContainsKey("p1") ? snap["p1"] as Dictionary<string, object> : null;
            var p2 = snap.ContainsKey("p2") ? snap["p2"] as Dictionary<string, object> : null;

            string newW1 = ReadStr(p1, "target_word", "");
            string newW2 = ReadStr(p2, "target_word", "");

            if (newW1 != _p1Target)
            {
                _p1Target = newW1;
                _updatingText = true;
                _p1Input.Text = "";
                _updatingText = false;
                _p1Errored = false;
            }
            if (newW2 != _p2Target)
            {
                _p2Target = newW2;
                _updatingText = true;
                _p2Input.Text = "";
                _updatingText = false;
                _p2Errored = false;
            }

            _p1TargetLabel.Text = string.IsNullOrEmpty(_p1Target) ? "En attente..." : _p1Target;
            _p2TargetLabel.Text = string.IsNullOrEmpty(_p2Target) ? "En attente..." : _p2Target;
            _vocalTargetLabel.Text = "Mot à prononcer : " + (string.IsNullOrEmpty(_p1Target) ? "—" : _p1Target);

            _p1StatsLabel.Text = string.Format("PV {0}/{1} | Combo x{2} | {3} WPM | Précision {4}%",
                ReadInt(p1, "hp", 100), ReadInt(p1, "max_hp", 100),
                ReadInt(p1, "combo", 1), ReadStr(p1, "wpm", "0"), ReadStr(p1, "accuracy", "100"));

            _p2StatsLabel.Text = string.Format("Château {0}/{1} (Bouclier {2}) | Combo x{3} | {4} WPM",
                ReadInt(p2, "hp", 250), ReadInt(p2, "max_hp", 250),
                ReadInt(p2, "shield", 0), ReadInt(p2, "combo", 1), ReadStr(p2, "wpm", "0"));

            if (_currentMode == "1v1")
            {
                int c1 = ReadInt(p1, "hp", 250), c1m = Math.Max(1, ReadInt(p1, "max_hp", 250));
                int c2 = ReadInt(p2, "hp", 250), c2m = Math.Max(1, ReadInt(p2, "max_hp", 250));
                _bossOrP1Bar.Maximum = c1m;
                _bossOrP1Bar.Value = Math.Max(0, Math.Min(c1m, c1));
                _p2Bar.Maximum = c2m;
                _p2Bar.Value = Math.Max(0, Math.Min(c2m, c2));
                _arenaSummaryLabel.Text = string.Format("Château J1 : {0}/{1} PV (Bouclier {2})", c1, c1m, ReadInt(p1, "shield", 0));
                _p2BarLabel.Text = string.Format("Château J2 : {0}/{1} PV (Bouclier {2})", c2, c2m, ReadInt(p2, "shield", 0));
            }
            else if (_currentMode == "vocal")
            {
                int goal = Math.Max(1, ReadInt(snap, "vocal_goal", GameConfig.VocalTargetWords));
                int ok = ReadInt(p1, "words_ok", 0);
                _bossOrP1Bar.Maximum = goal;
                _bossOrP1Bar.Value = Math.Max(0, Math.Min(goal, ok));
                _arenaSummaryLabel.Text = string.Format("Progression Orale : {0}/{1} mots | Clarté {2}%",
                    ok, goal, ReadStr(snap, "vocal_avg_confidence", "0"));
            }
            else
            {
                int bhp = ReadInt(snap, "boss_hp", 300), bmax = Math.Max(1, ReadInt(snap, "boss_max_hp", 300));
                _bossOrP1Bar.Maximum = bmax;
                _bossOrP1Bar.Value = Math.Max(0, Math.Min(bmax, bhp));
                _arenaSummaryLabel.Text = string.Format("Boss : {0}/{1} PV | Joueur 1 : {2}/{3} PV",
                    bhp, bmax, ReadInt(p1, "hp", 100), ReadInt(p1, "max_hp", 100));
            }

            UpdateVisiblePanels();

            if (_currentState == GameConfig.StateGameOver) _voice.Stop();
            else if (_currentState == GameConfig.StateSoloBoss) _p1Input.Focus();
        }

        private void UpdateVisiblePanels()
        {
            if (_platform.Role == PlatformRole.ClientP2Lan)
            {
                _p1Box.Visible = false;
                _vocalBox.Visible = false;
                _p2Box.Visible = true;
                _p2Box.Left = 14;
                _p2Box.Width = 888;
                _p2Bar.Visible = false;
                _p2BarLabel.Visible = false;
                return;
            }

            bool isVocal = _currentState == GameConfig.StateVocalTraining ||
                (_currentState == GameConfig.StateGameOver && _currentMode == "vocal");
            bool is1v1 = _currentState == GameConfig.StateDuel1v1 || _currentMode == "1v1";

            _vocalBox.Visible = isVocal;
            _p1Box.Visible = !isVocal;
            _p2Box.Visible = !isVocal && is1v1;
            _p2Bar.Visible = is1v1;
            _p2BarLabel.Visible = is1v1;

            if (is1v1)
            {
                _p1Box.Left = 14;
                _p1Box.Width = 435;
                _p2Box.Left = 468;
                _p2Box.Width = 435;
            }
            else
            {
                _p1Box.Left = 14;
                _p1Box.Width = 888;
            }
        }

        private void EnsureWhiteboardRunning(bool warnIfMissing)
        {
            try
            {
                if (Process.GetProcessesByName("Whiteboard").Length > 0)
                {
                    if (warnIfMissing && !_platform.IsWhiteboardOnline)
                    {
                        AppendLog("Whiteboard.exe est déjà ouvert sur une autre interface : fermez-le puis recliquez sur 'Whiteboard', ou passez son sélecteur sur '" + (_deviceCombo.SelectedItem ?? "Loopback") + " | " + (int)_portInput.Value + "'.");
                    }
                    else if (warnIfMissing)
                    {
                        AppendLog("Whiteboard.exe est déjà connecté.");
                    }
                    return;
                }
            }
            catch { }

            string wbPath = FindWhiteboardExecutable();
            if (wbPath == null)
            {
                if (warnIfMissing)
                {
                    using (var dlg = new OpenFileDialog { Filter = "Whiteboard|Whiteboard.exe|Exécutables|*.exe", Title = "Sélectionner Whiteboard.exe" })
                    {
                        if (dlg.ShowDialog(this) == DialogResult.OK) wbPath = dlg.FileName;
                    }
                }
            }

            if (wbPath == null || !File.Exists(wbPath)) return;

            string dev = _deviceCombo.SelectedItem != null ? _deviceCombo.SelectedItem.ToString() : "";
            int port = (int)_portInput.Value;
            string args = string.IsNullOrEmpty(dev) || dev == "127.0.0.1"
                ? "--port " + port
                : "--device \"" + dev + "\" --port " + port;

            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = wbPath,
                    WorkingDirectory = Path.GetDirectoryName(wbPath),
                    Arguments = args
                });
                AppendLog("Lancement de Whiteboard.exe...");
            }
            catch (Exception ex)
            {
                AppendLog("Impossible de lancer Whiteboard.exe : " + ex.Message);
            }
        }

        private static string FindWhiteboardExecutable()
        {
            string baseDir = AppDomain.CurrentDomain.BaseDirectory;
            string[] candidates = new[]
            {
                Path.Combine(baseDir, "Whiteboard.exe"),
                Path.GetFullPath(Path.Combine(baseDir, "..", "Whiteboard-win64", "Whiteboard-win64", "Whiteboard.exe")),
                Path.GetFullPath(Path.Combine(baseDir, "..", "..", "Whiteboard-win64", "Whiteboard-win64", "Whiteboard.exe"))
            };
            foreach (string c in candidates)
            {
                if (File.Exists(c)) return c;
            }
            return null;
        }

        private void LaunchIngescapeCircle()
        {
            string[] candidates = new[]
            {
                @"C:\Program Files\Ingescape\Ingescape Circle v4\Ingescape-Circle.exe",
                @"C:\Program Files (x86)\Ingescape\Ingescape Circle v4\Ingescape-Circle.exe"
            };
            string circlePath = null;
            foreach (string c in candidates)
            {
                if (File.Exists(c)) { circlePath = c; break; }
            }
            if (circlePath == null)
            {
                AppendLog("Ingescape-Circle.exe introuvable dans Program Files.");
                return;
            }
            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = circlePath,
                    WorkingDirectory = Path.GetDirectoryName(circlePath)
                });
                string dev = _deviceCombo.SelectedItem != null ? _deviceCombo.SelectedItem.ToString() : "Wi-Fi";
                AppendLog(string.Format("Ingescape Circle v4 lancé — sélectionnez '{0}' | {1} puis activez le bouton CONNECT.", dev, (int)_portInput.Value));
            }
            catch (Exception ex)
            {
                AppendLog("Impossible de lancer Ingescape Circle : " + ex.Message);
            }
        }

        private void LaunchSecondPlayerWindow()
        {
            string exePath = Process.GetCurrentProcess().MainModule.FileName;
            string dev = _deviceCombo.SelectedItem != null ? _deviceCombo.SelectedItem.ToString() : "";
            int port = (int)_portInput.Value;
            string args = "--client-p2 --port " + port + (string.IsNullOrEmpty(dev) ? "" : " --device \"" + dev + "\"");
            Process.Start(new ProcessStartInfo { FileName = exePath, Arguments = args });
        }

        private void AppendLog(string msg)
        {
            if (IsDisposed) return;
            if (InvokeRequired)
            {
                BeginInvoke(new Action(delegate { AppendLog(msg); }));
                return;
            }
            string line = DateTime.Now.ToString("HH:mm:ss") + " | " + msg;
            _logList.Items.Add(line);
            if (_logList.Items.Count > 120) _logList.Items.RemoveAt(0);
            _logList.TopIndex = _logList.Items.Count - 1;
        }

        private static string ReadStr(Dictionary<string, object> dict, string key, string fallback)
        {
            object val;
            if (dict != null && dict.TryGetValue(key, out val) && val != null) return val.ToString();
            return fallback;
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

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            _voice.Dispose();
            _platform.Dispose();
            base.OnFormClosing(e);
        }
    }
}
