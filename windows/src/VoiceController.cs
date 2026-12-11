using System;
using System.Globalization;
using System.Speech.Recognition;

namespace LexiSiege
{
    public sealed class VoiceController : IDisposable
    {
        private SpeechRecognitionEngine _engine;
        private bool _listening;

        public bool IsHardwareAvailable { get; private set; }
        public string StatusMessage { get; private set; }

        public event Action<string, double> WordRecognized;

        public VoiceController()
        {
            StatusMessage = "Reconnaissance vocale non initialisée";
        }

        public bool TryStart()
        {
            if (_listening) return true;
            try
            {
                RecognizerInfo chosen = null;
                foreach (var info in SpeechRecognitionEngine.InstalledRecognizers())
                {
                    if (info.Culture.TwoLetterISOLanguageName.Equals("fr", StringComparison.OrdinalIgnoreCase))
                    {
                        chosen = info;
                        break;
                    }
                    if (chosen == null) chosen = info;
                }

                if (chosen == null)
                {
                    IsHardwareAvailable = false;
                    StatusMessage = "Aucun moteur vocal Windows installé — utilisez le champ de simulation ci-dessous.";
                    return false;
                }

                _engine = new SpeechRecognitionEngine(chosen);
                var choices = new Choices(WordBankEngine.GetAllWords());
                var gb = new GrammarBuilder(choices) { Culture = chosen.Culture };
                _engine.LoadGrammar(new Grammar(gb));
                _engine.SpeechRecognized += OnSpeechRecognized;
                _engine.SetInputToDefaultAudioDevice();
                _engine.RecognizeAsync(RecognizeMode.Multiple);

                IsHardwareAvailable = true;
                _listening = true;
                StatusMessage = "Micro actif (" + chosen.Culture.Name + ") — prononcez le mot affiché.";
                return true;
            }
            catch (Exception ex)
            {
                IsHardwareAvailable = false;
                _listening = false;
                StatusMessage = "Micro indisponible (" + ex.Message + ") — mode simulation actif.";
                CleanupEngine();
                return false;
            }
        }

        public void Stop()
        {
            _listening = false;
            CleanupEngine();
        }

        private void CleanupEngine()
        {
            if (_engine != null)
            {
                try { _engine.RecognizeAsyncCancel(); } catch { }
                try { _engine.Dispose(); } catch { }
                _engine = null;
            }
        }

        private void OnSpeechRecognized(object sender, SpeechRecognizedEventArgs e)
        {
            if (e == null || e.Result == null) return;
            var handler = WordRecognized;
            if (handler != null) handler(e.Result.Text, e.Result.Confidence);
        }

        public void Dispose()
        {
            Stop();
        }
    }
}
