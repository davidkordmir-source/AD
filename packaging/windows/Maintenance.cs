using System;
using System.IO;
using System.Windows.Forms;

namespace Studio370 {
    static class Maintenance {
        [STAThread] static int Main(string[] args) {
            bool quiet = Array.IndexOf(args, "--quiet") >= 0;
            try {
                Product.RequireHost();
                Product.Check((args.Length == 1 || (args.Length == 2 && args[1] == "--quiet"))
                     && (args[0] == "--uninstall" || args[0] == "--restore"), "Choose Restore or Uninstall.");
                bool restore = args[0] == "--restore";
                var store = new Store(Product.Root);
                using (store.Lock()) {
                    Platform.CheckNotRunning();
                    store.Recover();
                    var message = restore ? "Restore the last backed-up installation of 3.7.0?\r\nThe current copy will also be saved."
                        : "Remove 3.7.0 for this user?\r\nPrevious versions, saved work, preferences and licenses will remain.";
                    if (!quiet && MessageBox.Show(message, Product.Name, MessageBoxButtons.YesNo,
                          MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return 2;
                    string saved;
                    if (restore) {
                        var backup = store.Latest();
                        Inventory.VerifyProgram(backup);
                        saved = store.Apply(backup, Platform.Initialize, app => Platform.Register(app, false));
                    } else {
                        saved = Inventory.Uninstall(store, Platform.Unregister, app => Platform.Register(app, false));
                    }
                    if (!quiet) MessageBox.Show((restore ? "Restored." : "Uninstalled.") +
                        (saved == null ? "" : "\r\nRetained files:\r\n" + saved), Product.Name);
                }
                return 0;
            } catch (Exception ex) {
                if (!quiet) MessageBox.Show(ex.Message, Product.Name, MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }
        }
    }
}
