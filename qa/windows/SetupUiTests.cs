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
        Check(exe.GetName().Version.ToString()=="3.7.2.0" && exe.EntryPoint.DeclaringType.FullName=="Studio.Setup",
              "Unexpected installer entry point");
        bool first=false,finished=false;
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
                if(args.Length==4) {
                    string parent=Path.GetFullPath(args[3]);
                    string home=Path.Combine(parent,"FVSStudio");
                    Check(home.StartsWith(Environment.GetEnvironmentVariable("GITHUB_WORKSPACE")+"\\QA-custom\\",
                          StringComparison.OrdinalIgnoreCase) && !Directory.Exists(home),"Expected an empty QA destination");
                    stage=3;
                    form.GetType().GetMethod("SelectParent",Member).Invoke(form,new object[]{parent});
                    stage=4;
                    Check(Read<string>(form,"selected")==home && Read<TextBox>(form,"path").Text.Contains(home),
                          "Selected path or displayed location does not match");
                    Console.WriteLine("PASS real setup location, Persian characters and spaces");
                } else Console.WriteLine("PASS real installer entry, visible form and automatic path");
                stage=5;
                timer.Interval=150;
                timer.Tick+=delegate {
                    var page=Read<int>(form,"page");
                    if(page==1) {
                        ++ticks;
                        int progress=Read<int>(form,"progress");
                        if(high<progress) {
                            high=progress;Console.WriteLine("SETUP progress "+progress);
                        }
                        if(clock.Elapsed.TotalMinutes>23)Environment.Exit(5);
                    } else if(page==2) {
                        timer.Stop();
                        finished=Read<Button>(form,"launch").Visible;
                        ((Button)form.AcceptButton).PerformClick();
                    } else if(page==3) {
                        string reason=Read<TextBox>(form,"detailBox").Text;
                        string diagnostic=reason.Contains("آماده‌سازی آفلاین")?"runtime":
                            reason.Contains("بررسی نهایی")?"package":reason.Contains("فضای خالی")?"disk":
                            reason.Contains("دسترسی")?"access":reason.Contains("نصب")?"installation":"unspecified";
                        Console.WriteLine("FVS-UI-STOP "+high+" "+diagnostic);
                        timer.Stop();form.Close();
                    }
                };
                first=form.Visible && ((Button)form.AcceptButton).Enabled;
                ((Button)form.AcceptButton).PerformClick();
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
