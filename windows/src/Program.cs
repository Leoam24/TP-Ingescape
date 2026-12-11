using System;
using System.Windows.Forms;

namespace LexiSiege
{
    internal static class Program
    {
        [STAThread]
        private static void Main(string[] args)
        {
            bool clientP2 = false;
            string device = null;
            int port = GameConfig.DefaultPort;

            for (int i = 0; i < args.Length; i++)
            {
                if (args[i] == "--client-p2")
                {
                    clientP2 = true;
                }
                else if (args[i] == "--device" && i + 1 < args.Length)
                {
                    device = args[++i];
                }
                else if (args[i] == "--port" && i + 1 < args.Length)
                {
                    int parsed;
                    if (int.TryParse(args[++i], out parsed)) port = parsed;
                }
            }

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new MainForm(clientP2, device, port));
        }
    }
}
