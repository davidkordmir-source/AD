// Build against the production form. No actual installer callback or shell writes.
using System;
using System.Diagnostics;
using System.IO;
using System.Drawing;
using System.Drawing.Imaging;
using System.Threading;
using System.Collections.Generic;
using System.Windows.Forms;
namespace Studio {
    internal static class WizardTests {
        static int count;
        static void Expect(bool ok,string message) {
            if(!ok)throw new InvalidDataException(message);
            ++count;
        }
        static Button Action(Wizard w) {return (Button)w.AcceptButton;}
        static bool Refuses(Action f) {try {f();return false;}catch(IOException){return true;}catch(InvalidDataException){return true;}}
        static void Capture(Wizard w,string file) {
            w.Refresh();Application.DoEvents();
            foreach(Control c in w.Controls) {
                if(!c.Visible)continue;
                Expect(w.ClientRectangle.Contains(c.Bounds),"A control is clipped: "+c.Name);
                if(c is Button)Expect(TextRenderer.MeasureText(c.Text,c.Font).Width+6<c.Width,"Button text too long: "+c.Text);
                if(c is Label) {
                    var size=TextRenderer.MeasureText(c.Text,c.Font,new Size(c.Width,10000),
                        TextFormatFlags.NoPrefix|TextFormatFlags.WordBreak);
                    Expect(size.Height<=c.Height+2,"Label clipped: "+c.Name);
                }
                foreach(Control other in w.Controls)
                    if(c!=other && other.Visible)
                        Expect(!c.Bounds.IntersectsWith(other.Bounds),"Control overlap: "+c.Name+" / "+other.Name);
            }
            using(var b=new Bitmap(w.Width,w.Height))
            using(var dst=new FileStream(file,FileMode.CreateNew)) {
                w.DrawToBitmap(b,new Rectangle(0,0,b.Width,b.Height));b.Save(dst,ImageFormat.Png);
            }
        }
        static void Until(Func<bool> done) {
            var sw=Stopwatch.StartNew();
            while(!done() && sw.ElapsedMilliseconds<8000) {Application.DoEvents();Thread.Sleep(12);}
            Expect(done(),"Wizard did not respond");
        }
        [STAThread] public static int Main(string[] args) {
            Product.RequireHost();
            Wizard.EnableDpi();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            string home=Path.GetFullPath(args[0]);
            Product.LocalOnly(home);Directory.CreateDirectory(home);
            string start=Path.Combine(home,"Local");
            Directory.CreateDirectory(start);
            string proposed=Platform.Under(start);
            Expect(Path.GetFileName(proposed)=="FVSStudio","Versioned root");
            Expect(proposed==Platform.Under(start),"Stable path");
            // Drive previews are lexical and need no physical D: or E: disk.
            Expect(Platform.Destination(@"D:\")==@"D:\FVSStudio","Drive root must gain an application subfolder");
            Expect(Platform.Destination(@"E:/Programs/")==@"E:\Programs\FVSStudio","Forward slashes");
            Expect(Platform.Destination(@"""E:\نقشه های من\FVSStudio\""")==@"E:\نقشه های من\FVSStudio",
                "Quoted folder with no duplicate suffix");
            string fit=@"D:\"+new string('x',Platform.RootLimit-4-Product.HomeName.Length);
            Expect(Platform.Destination(fit).Length==Platform.RootLimit,"Last valid backup length");
            foreach(var invalid in new[]{"",fit+"X",@"C:",@"C:relative",@"..\Maps",@"D:\A\..\B",@"E:\\Maps",
                    @"\\server\share",@"\\?\C:\Apps",@"F:\AUX.txt",@"E:\App.",@"D:\Bad ",
                    @"D:\x:stream",@"C:\%tmp%",@"C:\x!y",@"E:\A&B",@"D:\A^B",@"D:\*"})
                Expect(Refuses(delegate{Platform.Destination(invalid);}),"Unsafe destination was accepted");
            string missing=Path.Combine(home,"ت 1");
            Expect(!Directory.Exists(missing) && Platform.Under(missing)==Path.Combine(missing,Product.HomeName)
                && !Directory.Exists(missing),"Preview may not create folders");
            string blocked=Path.Combine(home,"temp");
            using(var item=new FileStream(blocked,FileMode.CreateNew,FileAccess.Write,FileShare.Read,512,FileOptions.DeleteOnClose))
                Expect(Refuses(delegate{Platform.Under(blocked);}),"A file cannot be a parent folder");
            Expect(Refuses(delegate{Platform.ValidateRoot(Path.Combine(start,"..","FVSStudio"));}),"Ambiguous path");
            Expect(Refuses(delegate{Platform.ValidateRoot(Path.Combine(start,new string('f',64),"FVSStudio"));}),"Long path");
            Expect(Refuses(delegate{Platform.ValidateRoot(Path.Combine(start,"FVS370"));}),"Previous version");
            var vals=new Dictionary<string,object>{{"DisplayName",Product.Name},{"DisplayVersion","3.7.5"},{"InstallLocation",Path.Combine(proposed,"App")}};
            Expect(Platform.RegisteredRoot(vals)==proposed,"Custom location persisted in a mock installation record");
            vals["DisplayVersion"]="3.7.2";
            Expect(Platform.RegisteredRoot(vals)==proposed,"Existing location preserved through upgrade");
            vals["DisplayVersion"]="3.7.0";
            Expect(Refuses(delegate{Platform.RegisteredRoot(vals);}),"Old registration");
            using(var w=new Wizard(@"C:\Maps\FVSStudio",false)) {
                w.Opacity=0;w.ShowInTaskbar=false;w.StartPosition=FormStartPosition.Manual;
                w.Location=new Point(-20000,-20000);w.Show();Application.DoEvents();
                // Render both languages without writing to a real profile.
                bool initial=DisplayLanguage.English;
                var editor=(TextBox)w.Controls["path"];
                Expect(!editor.ReadOnly,"New installation location is editable");
                editor.Text=@"D:\Apps\..";
                Expect(!Action(w).Enabled && !w.Controls["finalLocation"].Visible,"Reject ambiguous locations");
                editor.Text=@"D:\برنامه های من";
                Expect(Action(w).Enabled && w.Controls["finalLocation"].Text==@"D:\برنامه های من\FVSStudio",
                    "Resolve a pasted folder for display");
                w.SetDisplay(!initial);
                Expect(editor.Text==@"D:\برنامه های من","Preserve Unicode edits while switching languages");
                editor.Text=@"C:\Maps";
                foreach(bool en in new[]{false,true}) {
                    w.SetDisplay(en);
                    string prefix=en?"EN-":"";
                    foreach(int dpi in new[]{96,120,144,192}) {
                        w.Fit(dpi,new Rectangle(0,0,4000,2600));
                        w.Present(0,"");
                        Expect(Action(w).Text==(en?"Install":"شروع نصب"),"Start translation");
                        Expect(w.Controls["heading"].RightToLeft==(en?RightToLeft.No:RightToLeft.Yes),"Heading direction");
                        Expect(w.Controls["path"].RightToLeft==RightToLeft.No &&
                            w.Controls["finalLocation"].RightToLeft==RightToLeft.No &&
                            editor.Text==@"C:\Maps","Folder preserved across language and DPI changes");
                        Expect(w.Controls["language"].Text==(en?"فارسی":"English"),"Language affordance");
                        Expect((w.Controls["browse"].Left>w.Controls["path"].Left)==en,"Mirrored layout");
                        Capture(w,Path.Combine(home,prefix+"Start-"+dpi+".png"));
                        w.Present(1,en?"Checking files":"بررسی فایل‌ها");
                        w.Report(43,en?"Preparing the offline environment. This may take a few minutes.":
                            "آماده‌سازی محیط آفلاین ممکن است چند دقیقه طول بکشد.");
                        Expect(!w.Controls["language"].Enabled,"Language cannot change during a transaction");
                        Expect(w.Controls["percent"].Text==(en?"43%":"۴۳٪"),"Localized percent");
                        Capture(w,Path.Combine(home,prefix+"Progress-"+dpi+".png"));
                        string issue=InstallDialog.Problem(new UnauthorizedAccessException("synthetic marker"),en);
                        Expect(!issue.Contains("synthetic marker") && issue.Contains(en?"Access denied":"دسترسی"),"Sanitized error");
                        w.Present(3,issue);
                        Expect(w.Controls["details"].RightToLeft==(en?RightToLeft.No:RightToLeft.Yes),"Error text direction");
                        Capture(w,Path.Combine(home,prefix+"Error-"+dpi+".png"));
                        w.Present(2,@"C:\Maps\FVSStudio\Backups\Example");
                        Expect(Action(w).Text==(en?"Finish":"پایان"),"Finish translation");
                        Capture(w,Path.Combine(home,prefix+"Finish-"+dpi+".png"));
                    }
                }
                Expect(initial==DisplayLanguage.English,"Preview changed the user preference");
                w.SetDisplay(false);
                w.Fit(192,new Rectangle(0,0,1366,728));
                Expect(w.Width<=1366&&w.Height<=728,"Small screen fit");
                // Exercise the actual submit, error, retry and finish button handlers.
                w.SelectParent(start);
                Expect(editor.Text==proposed && w.Controls["finalLocation"].Text==proposed,"Selected folder displayed");
                editor.Text="\""+start+"\"";
                int calls=0;
                w.Present(0,"");
                w.InstallAction=delegate(string path,Action<int,string> callback) {
                    if(path!=proposed)throw new Exception("Path changed");
                    ++calls;callback(55,"نمونه");
                    if(calls==1)throw new IOException("آزمون خطا");
                    return null;
                };
                Action(w).PerformClick();Until(delegate{return w.Result==1;});
                w.SetDisplay(true);
                Expect(w.Controls["details"].Text.Contains("Cannot read or write files") &&
                    Action(w).Text=="Back to settings","Re-translate failed setup");
                w.SetDisplay(false);
                Action(w).PerformClick();Expect(Action(w).Text=="شروع نصب","Return to path");
                Action(w).PerformClick();Until(delegate{return w.Result==0;});
                Expect(calls==2 && Action(w).Text=="پایان","Two actions, retry successful");
                Action(w).PerformClick();
            }
            using(var w=new Wizard(@"C:\Maps\FVSStudio",true)) {
                w.Opacity=0;w.ShowInTaskbar=false;w.StartPosition=FormStartPosition.Manual;
                w.Location=new Point(-20000,-20000);w.Show();Application.DoEvents();
                w.SetDisplay(true);
                var current=(TextBox)w.Controls["path"];
                w.SelectParent(start);
                Expect(Action(w).Text=="Repair" && !w.Controls["browse"].Enabled && current.ReadOnly &&
                    current.Text==@"C:\Maps\FVSStudio","Fixed repair location");
                w.ConfigureExisting(true,delegate(string location,Action<int,string> progress){throw new Exception("Not invoked");});
                Expect(Action(w).Text=="Upgrade" && w.Controls["restore"].Text=="Restore","Previous version controls");
                w.SetDisplay(false);
                Expect(Action(w).Text=="شروع ارتقا" && w.Controls["restore"].Text=="بازگردانی","Previous version in Persian");
                w.Close();
            }
            Console.WriteLine("PASS bilingual wizard checks "+count+"; four views x four DPI settings x two languages; no user installation.");
            return 0;
        }
    }
}
