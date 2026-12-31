// Real installer entry and WinForms event loop on an ephemeral hosted Windows runner.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Windows.Forms;

internal static class SetupUiTests {
    const BindingFlags Member=BindingFlags.NonPublic|BindingFlags.Public|BindingFlags.Instance;
    static T Read<T>(Form form,string field) {
        return (T)form.GetType().GetField(field,Member).GetValue(form);
    }
    static void Check(bool ok,string message) {
        if(!ok)throw new InvalidOperationException(message);
    }
    // Inspect only the modal confirmation itself. No maintenance action is
    // registered or invoked, and both keyboard defaults must be cancel.
    static void CheckCancel(Assembly exe,Form owner,bool restore,bool en) {
        var confirm=exe.GetType("Studio.InstallDialog",true).GetMethod("Confirm",BindingFlags.NonPublic|BindingFlags.Static);
        bool verified=false;
        using(var probe=new Timer()) {
            var watch=Stopwatch.StartNew();
            probe.Interval=80;
            probe.Tick+=delegate {
                if(watch.ElapsedMilliseconds>8000)Environment.Exit(8);
                if(Application.OpenForms.Count!=2)return;
                var dialog=Application.OpenForms[1];
                if(dialog==owner || !dialog.Visible)return;
                probe.Stop();
                var cancel=dialog.CancelButton as Button;
                string action=restore?(en?"Restore":"بازگردانی"):(en?"Uninstall":"حذف برنامه");
                bool translated=false,body=false;
                foreach(Control c in dialog.Controls) {
                    if(c is Button && c.Text==action)translated=true;
                    if(c is TextBox && c.RightToLeft==(en?RightToLeft.No:RightToLeft.Yes) &&
                       c.Text.Contains(en?(restore?"backup":"Licenses"):(restore?"پشتیبان":"مجوز")))body=true;
                }
                verified=cancel!=null && dialog.AcceptButton==cancel && cancel.Text==(en?"Cancel":"انصراف") &&
                    cancel.DialogResult==DialogResult.Cancel && translated && body;
                if(verified)cancel.PerformClick();else dialog.Close();
            };
            probe.Start();
            bool accepted=(bool)confirm.Invoke(null,new object[]{owner,restore});
            Check(verified && !accepted,"Unsafe or untranslated maintenance confirmation");
        }
    }
    static int stage;
    [STAThread] static int Main(string[] args) {
        try { return Exercise(args); }
        catch(Exception problem) {
            var error=problem.GetBaseException();
            Console.WriteLine("FVS-UI-ERROR "+stage+" "+error.GetType().Name+" "+error.HResult.ToString("X8"));
            return 7;
        }
    }
    static int Exercise(string[] args) {
        stage=1;
        Check((args.Length==3 || args.Length==4) && args[2]=="--disposable-profile" &&
              Environment.GetEnvironmentVariable("HOSTED")=="github-hosted" &&
              Environment.GetEnvironmentVariable("RUNNER_OS")=="Windows" &&
              Environment.GetEnvironmentVariable("GITHUB_ACTIONS")=="true","Use a hosted disposable runner");
        string file=Path.GetFullPath(args[0]);
        using(var sha=SHA256.Create())using(var stream=File.OpenRead(file))
            Check(BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant()==args[1],
                  "Setup digest mismatch");
        var exe=Assembly.LoadFile(file);
        Check(exe.GetName().Version.ToString()=="3.7.4.0" && exe.EntryPoint.DeclaringType.FullName=="Studio.Setup",
              "Unexpected installer entry point");
        bool first=false,finished=false;
        bool english=args.Length==4;
        string preference=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "FastViewshedStudio","Display","language.txt");
        bool initialEnglish=File.Exists(preference) && File.ReadAllText(preference).Trim()=="en";
        int ticks=0,high=0;
        var clock=Stopwatch.StartNew();
        using(var timer=new Timer()) {
            EventHandler ready=null;
            ready=delegate {
                if(Application.OpenForms.Count!=1)return;
                var form=Application.OpenForms[0];
                Check(form.GetType().FullName=="Studio.Wizard" && Read<int>(form,"page")==0,"Wizard not ready");
                Application.Idle-=ready;
                stage=2;
                // Only in a disposable profile. Exercise the actual button and
                // user setting before running the default and custom installs.
                var language=Read<Button>(form,"language");
                var path=Read<TextBox>(form,"path");
                var unchanged=path.Text;
                Check(Read<bool>(form,"english")==initialEnglish,"Saved language was not loaded");
                int previews=0;
                foreach(bool target in new[]{!initialEnglish,initialEnglish,english}) {
                    if(Read<bool>(form,"english")!=target)language.PerformClick();
                    Check(Read<bool>(form,"english")==target && File.ReadAllText(preference)==(target?"en":"fa"),
                          "Choice was not saved");
                    Check(Read<Label>(form,"heading").RightToLeft==(target?RightToLeft.No:RightToLeft.Yes) &&
                          ((Button)form.AcceptButton).Text==(target?"Install":"شروع نصب") &&
                          path.Text==unchanged && path.RightToLeft==RightToLeft.No &&
                          (Read<Button>(form,"browse").Left>path.Left)==target,
                          "Switching language affected the destination or layout");
                    if(previews++<2) {
                        CheckCancel(exe,form,true,target);
                        CheckCancel(exe,form,false,target);
                    }
                }
                Console.WriteLine("PASS real installer language toggle, saved preference and directional layout");
                Console.WriteLine("PASS real bilingual restore and uninstall prompts default to cancel");
                var field=form.GetType().GetField("InstallAction",Member);
                var install=(Func<string,Action<int,string>,string>)field.GetValue(form);
                Func<string,Action<int,string>,string> observe=delegate(string location,Action<int,string> progress) {
                    try { return install(location,progress); }
                    catch(Exception issue) {
                        // No user strings or paths. Surface only the native status
                        // and method names from our own binary on disposable hosts.
                        var cause=issue.GetBaseException();
                        Console.WriteLine("FVS-UI-CAUSE "+cause.GetType().Name+" "+cause.HResult.ToString("X8"));
                        foreach(var frame in new StackTrace(issue,false).GetFrames() ?? new StackFrame[0]) {
                            var method=frame.GetMethod();
                            if(method!=null && method.DeclaringType!=null && method.DeclaringType.Assembly==exe)
                                Console.WriteLine("FVS-UI-FRAME "+method.Name);
                        }
                        throw;
                    }
                };
                field.SetValue(form,observe);
                string expectedLocation=unchanged;
                if(args.Length==4) {
                    string parent=Path.GetFullPath(args[3]);
                    string home=Path.Combine(parent,"FVSStudio");
                    Check(home.StartsWith(Environment.GetEnvironmentVariable("GITHUB_WORKSPACE")+"\\QA-custom\\",
                          StringComparison.OrdinalIgnoreCase) && !Directory.Exists(home),"Expected an empty QA destination");
                    stage=3;
                    Check(!path.ReadOnly,"Fresh path is read only");
                    path.Text=@"D:\Maps\..";
                    var preview=Read<Label>(form,"finalLocation");
                    Check(!((Button)form.AcceptButton).Enabled && !preview.Visible,"Traversal was accepted");
                    path.Text=@"E:\";
                    Check(((Button)form.AcceptButton).Enabled && preview.Text==@"E:\FVSStudio",
                        "Drive-root preview must append a private application folder");
                    path.SelectAll();
                    path.SelectedText="\""+parent+"\""; // Explorer's Copy as path format
                    stage=4;
                    expectedLocation=home;
                    Check(((Button)form.AcceptButton).Enabled && preview.Visible && preview.Text==home &&
                          !Directory.Exists(home),"The path preview was wrong or wrote to the drive");
                    Console.WriteLine("PASS real typed setup location, Persian characters and spaces");
                } else Console.WriteLine("PASS real installer entry, visible form and automatic path");
                stage=5;
                timer.Interval=150;
                timer.Tick+=delegate {
                    var page=Read<int>(form,"page");
                    if(page==1) {
                        ++ticks;
                        Check(!language.Enabled,"Unexpected language change during setup");
                        int progress=Read<int>(form,"progress");
                        if(high<progress) {
                            high=progress;Console.WriteLine("SETUP progress "+progress);
                        }
                        if(clock.Elapsed.TotalMinutes>23)Environment.Exit(5);
                    } else if(page==2) {
                        timer.Stop();
                        finished=Read<Button>(form,"launch").Visible &&
                            ((Button)form.AcceptButton).Text==(english?"Finish":"پایان");
                        if(english!=initialEnglish)language.PerformClick();
                        Check(Read<bool>(form,"english")==initialEnglish,"Preference restoration failed");
                        ((Button)form.AcceptButton).PerformClick();
                    } else if(page==3) {
                        string reason=Read<TextBox>(form,"detailBox").Text;
                        string diagnostic=reason.Contains("آماده‌سازی آفلاین")||reason.Contains("Offline setup")?"runtime":
                            reason.Contains("بررسی نهایی")||reason.Contains("verification")?"package":
                            reason.Contains("فضای خالی")||reason.Contains("disk space")?"disk":
                            reason.Contains("دسترسی")||reason.Contains("Access denied")?"access":
                            reason.Contains("نصب")||reason.Contains("installation")?"installation":"unspecified";
                        Console.WriteLine("FVS-UI-STOP "+high+" "+diagnostic);
                        timer.Stop();form.Close();
                    }
                };
                first=form.Visible && ((Button)form.AcceptButton).Enabled;
                ((Button)form.AcceptButton).PerformClick();
                Check(Read<string>(form,"selected")==expectedLocation,"Setup changed the submitted destination");
                timer.Start();
            };
            Application.Idle+=ready;
            int code=(int)exe.EntryPoint.Invoke(null,new object[]{new string[0]});
            stage=6;
            Console.WriteLine("FVS-UI-END "+code+" "+high+" "+ticks);
            Check(code==0 && first && finished && high>=43 && ticks>3,"Setup UI did not complete");
            Console.WriteLine("PASS actual installer main and buttons, responsive progress and completion, no automatic launch");
        }
        return 0;
    }
}
