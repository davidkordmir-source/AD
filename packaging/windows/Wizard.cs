using System;
using System.IO;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace Studio {
    internal sealed class Wizard : Form {
        [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr mode);
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
        public static void EnableDpi() {
            try { if(!SetProcessDpiAwarenessContext(new IntPtr(-4)))SetProcessDPIAware(); }
            catch(EntryPointNotFoundException) {SetProcessDPIAware();}
        }

        internal static readonly Color Ink=Color.FromArgb(10,36,56), Teal=Color.FromArgb(0,108,103),
            Muted=Color.FromArgb(66,89,107), Paper=Color.FromArgb(248,251,252),
            Line=Color.FromArgb(209,224,230), Alert=Color.FromArgb(166,55,32);
        const int W=932,H=568, Rail=680;
        const TextFormatFlags Rtl=TextFormatFlags.RightToLeft|TextFormatFlags.Right|
            TextFormatFlags.VerticalCenter|TextFormatFlags.NoPrefix;
        readonly string[] stages={"محل نصب","نصب برنامه","پایان"};
        readonly string[] details={"انتخاب پوشه و بررسی فضا","آماده‌سازی و ثبت در ویندوز","بررسی نتیجه"};
        readonly bool fixedPath;
        bool upgrading,restoring;
        Func<string,Action<int,string>,string> restoreAction;
        readonly SoftButton restore=new SoftButton(),launch=new SoftButton();
        readonly System.Windows.Forms.Timer elapsed=new System.Windows.Forms.Timer();
        readonly System.Diagnostics.Stopwatch duration=new System.Diagnostics.Stopwatch();
        string step="";
        internal void ConfigureExisting(bool previous,Func<string,Action<int,string>,string> rollback) {
            upgrading=previous;restoreAction=rollback;
            Present(0,"");
        }
        void TimeLabel() {
            int seconds=(int)duration.Elapsed.TotalSeconds;
            status.Text=step+"    •    "+Fa(seconds/60)+" دقیقه و "+Fa(seconds%60)+" ثانیه";
            status.AccessibleName=status.Text;
        }
        void OpenStudio() {
            try {
                var home=Platform.ExistingRoot();
                Product.Check(home!=null && home==selected,"نشانی نصب تغییر کرده است.");
                var dir=Path.Combine(home,"App");
                var file=Path.Combine(dir,"FastViewshed.exe");
                Product.LocalOnly(file);
                Product.Check(Store.Owned(dir) && Inventory.Read(dir)["FastViewshed.exe"]==Product.Hash(file),
                    "کنترل فایل اجرایی ناموفق بود.");
                System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(file) {
                    WorkingDirectory=dir, UseShellExecute=false
                });
                Close();
            } catch(Exception) {
                MessageBox.Show(this,"برنامه باز نشد. فایل نصب را برای ترمیم دوباره باز کنید.",Product.Name,
                                  MessageBoxButtons.OK,MessageBoxIcon.Error);
            }
        }
        readonly Label heading=new Label(), intro=new Label(), status=new Label(),
            pathTitle=new Label(), description=new Label(), percent=new Label();
        readonly TextBox path=new TextBox(), detailBox=new TextBox();
        readonly SoftButton browse=new SoftButton(), primary=new SoftButton(), secondary=new SoftButton();
        readonly ToolTip hints=new ToolTip();
        readonly Meter accessibleBar=new Meter();
        readonly Icon mark;
        [DllImport("shell32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
        static extern int SHDefExtractIconW(string file,int index,uint flags,out IntPtr large,IntPtr small,uint size);
        [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr value);
        static Icon LargeIcon() {
            IntPtr h;
            string file=typeof(Wizard).Assembly.Location;
            if(SHDefExtractIconW(file,0,0,out h,IntPtr.Zero,128)!=0||h==IntPtr.Zero)
                return Icon.ExtractAssociatedIcon(file);
            try {return (Icon)Icon.FromHandle(h).Clone();}finally{DestroyIcon(h);}
        }
        sealed class Meter : ProgressBar {
            internal Meter() {
                SetStyle(ControlStyles.UserPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.AllPaintingInWmPaint,true);
            }
            protected override void OnPaint(PaintEventArgs e) {
                var g=e.Graphics;g.Clear(Color.White);g.SmoothingMode=SmoothingMode.AntiAlias;
                using(var track=Shape(new RectangleF(0,0,Width-1,Height-1),Height/2f))
                using(var brush=new SolidBrush(Line))g.FillPath(brush,track);
                int len=(int)Math.Round((Width-1)*(Value/100.0));
                if(len>0)using(var p=Shape(new RectangleF(Width-1-len,0,len,Height-1),Height/2f))
                using(var green=new SolidBrush(Teal))g.FillPath(green,p);
            }
        }
        float scale=1;
        int page, progress;
        bool busy;
        string selected;
        public Func<string,Action<int,string>,string> InstallAction;
        public int Result {get;private set;}

        static Font Face(float px,bool bold) {
            return new Font("Segoe UI",px,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);
        }
        static GraphicsPath Shape(RectangleF rect,float radius) {
            var p=new GraphicsPath();float d=Math.Min(2*radius,Math.Min(rect.Width,rect.Height));
            p.AddArc(rect.Left,rect.Top,d,d,180,90);
            p.AddArc(rect.Right-d,rect.Top,d,d,270,90);
            p.AddArc(rect.Right-d,rect.Bottom-d,d,d,0,90);
            p.AddArc(rect.Left,rect.Bottom-d,d,d,90,90);
            p.CloseFigure();return p;
        }
        sealed class SoftButton : Button {
            public bool Filled;
            protected override void OnPaint(PaintEventArgs e) {
                var g=e.Graphics;g.SmoothingMode=SmoothingMode.AntiAlias;
                g.Clear(Parent.BackColor);
                bool hot=Enabled && ClientRectangle.Contains(PointToClient(Cursor.Position));
                Color fill=Filled?(hot?Color.FromArgb(0,83,81):Teal):(hot?Color.FromArgb(228,245,243):Color.White);
                if(!Enabled)fill=Color.FromArgb(223,232,235);
                var b=new RectangleF(1,1,Width-3,Height-3);
                using(var p=Shape(b,Height*.20f))
                using(var bg=new SolidBrush(fill))
                using(var pen=new Pen(Filled?fill:Line,1.3f)) {
                    g.FillPath(bg,p);g.DrawPath(pen,p);
                }
                var fg=Enabled?(Filled?Color.White:Teal):Muted;
                TextRenderer.DrawText(g,Text,Font,ClientRectangle,fg,TextFormatFlags.RightToLeft|
                    TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPrefix);
                if(Focused && ShowFocusCues) {
                    var rect=Rectangle.Inflate(ClientRectangle,-6,-6);
                    ControlPaint.DrawFocusRectangle(g,rect,fg,fill);
                }
            }
            protected override void OnMouseEnter(EventArgs e){base.OnMouseEnter(e);Invalidate();}
            protected override void OnMouseLeave(EventArgs e){base.OnMouseLeave(e);Invalidate();}
        }
        void LabelStyle(Label label, Color color) {
            label.RightToLeft=RightToLeft.Yes;
            label.TextAlign=ContentAlignment.MiddleLeft;
            label.AutoEllipsis=false;label.UseMnemonic=false;
            label.ForeColor=color;label.BackColor=Color.Transparent;Controls.Add(label);
        }
        void ButtonStyle(SoftButton b,string caption,int tab,bool filled) {
            b.Text=caption;b.AccessibleName=caption;b.TabIndex=tab;b.Filled=filled;
            b.Cursor=Cursors.Hand;b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;
            b.RightToLeft=RightToLeft.Yes;b.UseVisualStyleBackColor=false;
            Controls.Add(b);
        }
        public Wizard(string initial,bool existing) {
            Text="نصب Fast Viewshed Studio Ultra";
            AccessibleName=Text;
            FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;
            StartPosition=FormStartPosition.CenterScreen;AutoScaleMode=AutoScaleMode.None;
            DoubleBuffered=true;BackColor=Color.White;KeyPreview=true;
            Icon=Icon.ExtractAssociatedIcon(typeof(Wizard).Assembly.Location);
            mark=LargeIcon();
            selected=initial;fixedPath=existing;Result=2;
            LabelStyle(heading,Ink);LabelStyle(intro,Muted);LabelStyle(status,Teal);
            LabelStyle(pathTitle,Ink);LabelStyle(description,Muted);LabelStyle(percent,Teal);
            percent.TextAlign=ContentAlignment.MiddleCenter;
            path.ReadOnly=true;path.BorderStyle=BorderStyle.None;path.BackColor=Paper;path.ForeColor=Ink;
            path.TabIndex=0;path.AccessibleName="مسیر نهایی نصب";path.RightToLeft=RightToLeft.No;
            Controls.Add(path);
            detailBox.Multiline=true;detailBox.ReadOnly=true;detailBox.BorderStyle=BorderStyle.None;
            detailBox.ScrollBars=ScrollBars.Vertical;detailBox.BackColor=Paper;detailBox.ForeColor=Ink;
            detailBox.TabIndex=1;detailBox.AccessibleName="جزئیات نتیجهٔ نصب";Controls.Add(detailBox);
            ButtonStyle(browse,"انتخاب پوشه",1,false);
            ButtonStyle(primary,"شروع نصب",2,true);
            ButtonStyle(secondary,"انصراف",3,false);
            ButtonStyle(restore,"بازگردانی",4,false);
            ButtonStyle(launch,"اجرای برنامه",4,false);
            elapsed.Interval=1000;
            elapsed.Tick+=delegate{if(busy)TimeLabel();};
            restore.Click+=delegate {
                if(!busy && restoreAction!=null && MessageBox.Show(this,
                    "به نصب پشتیبان بازگردید؟ از فایل‌های نسخهٔ فعلی نیز پشتیبان گرفته می‌شود.",
                    Product.Name,MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2,
                    MessageBoxOptions.RightAlign|MessageBoxOptions.RtlReading)==DialogResult.Yes)StartInstall(true);
            };
            launch.Click+=delegate{OpenStudio();};
            hints.SetToolTip(browse,"انتخاب محل نصب با کلید F4");
            accessibleBar.AccessibleName="درصد تکمیل نصب";
            accessibleBar.TabStop=false;accessibleBar.RightToLeft=RightToLeft.Yes;
            accessibleBar.RightToLeftLayout=false;
            Controls.Add(accessibleBar);
            primary.Click+=delegate {if(page==2)Close();else if(page==3)Present(0,"");else StartInstall(false);};
            secondary.Click+=delegate {if(!busy)Close();};
            browse.Click+=delegate {Pick();};
            FormClosing+=delegate(object o,FormClosingEventArgs e){if(busy)e.Cancel=true;};
            AcceptButton=primary;CancelButton=secondary;
            float dpi;
            using(var g=CreateGraphics())dpi=g.DpiX;
            Fit(dpi,Screen.FromControl(this).WorkingArea);
            Present(0,"");
        }

        int U(float x){return (int)Math.Round(x*scale);}
        void Place(Control c,int x,int y,int w,int h,float font,bool bold) {
            c.Bounds=new Rectangle(U(x),U(y),U(w),U(h));
            c.Font=Face(font*scale,bold);
        }
        // Layout is calculated from logical coordinates each time. Avoid scaling
        // an already scaled set of bounds when a monitor's DPI changes.
        internal void Fit(float dpi,Rectangle space) {
            float factor=Math.Min((space.Width-24f)/W,(space.Height-66f)/H);
            scale=Math.Max(.62f,Math.Min(dpi/96f,factor));
            SuspendLayout();
            ClientSize=new Size(U(W),U(H));
            Place(heading,34,65,600,57,31,true);
            Place(intro,38,121,596,57,16,false);
            Place(pathTitle,44,183,590,35,15,true);
            Place(path,208,241,406,32,15,false);
            Place(browse,55,232,138,44,15,true);
            Place(status,42,294,592,44,16,true);
            Place(description,44,343,542,112,15,false);
            Place(percent,42,183,90,35,21,true);
            Place(primary,442,495,192,48,17,true);
            Place(secondary,42,495,112,48,16,true);
            Place(restore,175,495,145,48,16,true);
            Place(launch,42,495,192,48,16,true);
            Place(detailBox,65,233,547,112,15,false);
            accessibleBar.Bounds=new Rectangle(U(46),U(239),U(585),U(12));
            ResumeLayout(false);Invalidate(true);
        }
        protected override void WndProc(ref Message m) {
            if(m.Msg==0x02E0 && primary!=null && IsHandleCreated) {
                var area=Screen.FromControl(this).WorkingArea;
                int dpi=(int)(m.WParam.ToInt64() & 0xffff);
                if(dpi>=72)Fit(dpi,area);
                m.Result=IntPtr.Zero;return;
            }
            base.WndProc(ref m);
        }
        protected override bool ProcessCmdKey(ref Message msg,Keys key) {
            if(key==Keys.F4 && !busy && page==0 && !fixedPath){Pick();return true;}
            if(key==Keys.Escape && !busy){Close();return true;}
            if(key==Keys.Escape && busy)return true;
            return base.ProcessCmdKey(ref msg,key);
        }
        internal void SelectParent(string location) {
            if(busy || fixedPath)return;
            string changed=Platform.Under(location);
            Platform.Preflight(changed,null);
            selected=changed;Present(0,"");
        }
        void Pick() {
            using(var d=new FolderBrowserDialog()) {
                d.Description="پوشهٔ مقصد را انتخاب کنید. برنامه داخل زیرپوشهٔ FVSStudio نصب می‌شود.";
                var parent=Path.GetDirectoryName(selected);
                if(Directory.Exists(parent))d.SelectedPath=parent;
                if(d.ShowDialog(this)!=DialogResult.OK)return;
                try {SelectParent(d.SelectedPath);}
                catch(Exception ex){Present(3,ex.Message);}
            }
        }
        static string Fa(int n) {
            string s=n.ToString(System.Globalization.CultureInfo.InvariantCulture);
            for(int i=0;i<10;i++)s=s.Replace((char)('0'+i),(char)('۰'+i));
            return s;
        }
        internal void Present(int phase,string note) {
            page=phase;busy=page==1;
            if(!busy){elapsed.Stop();duration.Stop();}
            if(page==0)restoring=false;
            restore.Visible=page==0 && restoreAction!=null;
            launch.Visible=page==2 && !restoring;
            bool ready=page==0, done=page==2, failed=page==3;
            path.Visible=browse.Visible=ready;
            browse.Enabled=!fixedPath && ready;
            primary.Visible=!busy;secondary.Visible=!busy && !done;
            detailBox.Visible=done||failed;
            accessibleBar.Visible=percent.Visible=busy;
            status.ForeColor=failed?Alert:Teal;
            if(ready) {
                heading.Text=upgrading?"ارتقای برنامه":(fixedPath?"ترمیم برنامه":"محل نصب را انتخاب کنید");
                intro.Text=upgrading?"نسخهٔ قبلی حفظ می‌شود و تنها یک ورودی برنامه روی دسکتاپ و در منوی شروع می‌ماند.":
                    fixedPath?"از نصب فعلی پیش از جایگزینی پشتیبان گرفته می‌شود.":
                    "برنامه برای حساب فعلی ویندوز نصب می‌شود. می‌توانید مسیر پیشنهادی را تغییر دهید.";
                pathTitle.Text="مسیر نهایی نصب";
                path.Text=selected;path.SelectionStart=0;path.SelectionLength=0;
                hints.SetToolTip(path,selected);
                status.Text="حداقل ۴ گیگابایت فضای خالی لازم است";
                description.Text="نصب آفلاین، بدون نیاز به نسخه‌های قبلی\r\n\r\nفایل اجرایی روی دسکتاپ و ثبت در فهرست برنامه‌های ویندوز";
                primary.Text=upgrading?"شروع ارتقا":(fixedPath?"ترمیم":"شروع نصب");
                browse.Text=fixedPath?"مسیر نصب فعلی":"انتخاب پوشه";
            } else if(busy) {
                heading.Text=restoring?"در حال بازگردانی":(upgrading?"در حال ارتقا":"در حال نصب برنامه");
                intro.Text="تا پایان بررسی و ثبت فایل‌ها، این پنجره را باز نگه دارید.";
                pathTitle.Text="پیشرفت نصب";
                step=note;TimeLabel();
                description.Text="نصب بدون اینترنت انجام می‌شود. سرعت آماده‌سازی به دیسک و توان رایانه بستگی دارد.";
                percent.Text=Fa(progress)+"٪";accessibleBar.Value=progress;
            } else {
                heading.Text=done?(restoring?"بازگردانی انجام شد":"نصب با موفقیت انجام شد"):"عملیات کامل نشد";
                intro.Text=done?"برنامه را از منوی شروع یا فایل اجرایی روی دسکتاپ باز کنید.":
                    "جزئیات زیر را بررسی کنید. پس از رفع مشکل می‌توانید به مرحلهٔ انتخاب مسیر برگردید.";
                pathTitle.Text=done?(restoring?"پشتیبان پیش از بازگشت":"محل نصب و پشتیبان"):"جزئیات خطا";
                detailBox.RightToLeft=done?RightToLeft.No:RightToLeft.Yes;
                detailBox.Text=done?(restoring?note:Path.Combine(selected,"App")+(String.IsNullOrEmpty(note)?"":"\r\n\r\nBackup   "+note)):note;
                detailBox.SelectionStart=0;
                status.Text="";
                description.Text=done?"برای اجرای برنامه به مجوز معتبر همین دستگاه نیاز دارید.":
                    "فضای آزاد، دسترسی به پوشه و بسته بودن برنامه را بررسی کنید. پشتیبان‌های قبلی را نگه دارید.";
                primary.Text=done?"پایان":"بازگشت به تنظیمات";
                secondary.Text=failed?"بستن":"انصراف";
            }
            if(!failed)secondary.Text="انصراف";
            primary.AccessibleName=primary.Text;status.AccessibleName=status.Text;
            heading.AccessibleName=heading.Text;
            if(!busy)ActiveControl=primary;
            Invalidate(true);
        }
        internal void Report(int value,string message) {
            if(InvokeRequired) {BeginInvoke((Action<int,string>)Report,value,message);return;}
            if(!busy)return;
            progress=Math.Max(0,Math.Min(100,value));
            accessibleBar.Value=progress;accessibleBar.Invalidate();
            percent.Text=Fa(progress)+"٪";
            step=message;TimeLabel();
            Invalidate();
        }
        void StartInstall(bool rollback) {
            if(busy || page!=0 || InstallAction==null)return;
            restoring=rollback;
            var action=rollback?restoreAction:InstallAction;
            if(action==null)return;
            duration.Restart();elapsed.Start();progress=0;Present(1,"بررسی مسیر و فضای دیسک");
            string location=selected;
            var worker=new Thread(new ThreadStart(delegate {
                try {
                    string saved=action(location,Report);
                    BeginInvoke(new Action(delegate {Result=0;Present(2,saved);}));
                } catch(Exception ex) {
                    BeginInvoke(new Action(delegate {Result=1;Present(3,ex.Message);}));
                }
            }));
            worker.SetApartmentState(ApartmentState.STA);
            worker.Start();
        }
        void DrawText(Graphics g,string text,int x,int y,int w,int h,float size,Color color,bool bold,TextFormatFlags flags) {
            using(var f=Face(scale*size,bold)) TextRenderer.DrawText(g,text,f,
                new Rectangle(U(x),U(y),U(w),U(h)),color,flags|TextFormatFlags.NoPadding|TextFormatFlags.NoPrefix);
        }
        void Surface(Graphics g,int x,int y,int w,int h,int rad,Color color) {
            using(var b=new SolidBrush(color))
            using(var p=Shape(new RectangleF(U(x),U(y),U(w),U(h)),U(rad)))g.FillPath(b,p);
        }
        protected override void OnPaint(PaintEventArgs e) {
            base.OnPaint(e);
            var g=e.Graphics;g.SmoothingMode=SmoothingMode.AntiAlias;
            var mint=Color.FromArgb(94,232,207);
            var secondaryColor=Color.FromArgb(178,207,220);
            var ltr=TextFormatFlags.Left|TextFormatFlags.VerticalCenter;
            var center=TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter;
            using(var wash=new LinearGradientBrush(new Point(0,0),new Point(0,U(H)),Ink,Color.FromArgb(8,72,84))) {
                g.FillRectangle(wash,U(Rail),0,Width-U(Rail),Height);
            }
            var state=g.Save();
            g.SetClip(new Rectangle(U(Rail),0,U(W-Rail),U(H)));
            using(var pen=new Pen(Color.FromArgb(55,130,224,205),Math.Max(1f,scale))) {
                for(int i=0;i<19;i++) {
                    float y=426+i*9;
                    g.DrawBezier(pen,U(638),U(y+i*2),U(767),U(y-20-i*4),U(789),U(y+152-i*3),U(967),U(y-36));
                }
            }
            g.Restore(state);
            if(mark!=null)using(var image=mark.ToBitmap()) {
                g.InterpolationMode=InterpolationMode.HighQualityBicubic;
                g.DrawImage(image,new Rectangle(U(855),U(31),U(47),U(47)));
            }
            DrawText(g,"Fast Viewshed",704,34,141,26,19,Color.White,true,ltr);
            DrawText(g,"STUDIO  ULTRA",705,59,136,19,12,mint,true,ltr);
            int active=page==3?1:page;
            for(int i=0;i<3;i++) {
                int y=146+i*82;
                if(i==active)Surface(g,694,y-10,224,70,14,Color.FromArgb(32,175,240,227));
                if(i<2)using(var pen=new Pen(Color.FromArgb(85,183,225,221),U(1)))g.DrawLine(pen,U(882),U(y+45),U(882),U(y+84));
                bool error=page==3&&i==1;
                var circle=error?Color.FromArgb(255,188,160):i<=active?mint:Color.FromArgb(47,85,102);
                Surface(g,865,y+5,34,34,17,circle);
                DrawText(g,error?"!":(i<active?"✓":Fa(i+1)),865,y+4,34,34,17,i<=active?Ink:Color.White,true,center);
                DrawText(g,stages[i],705,y-6,145,32,17,Color.White,true,Rtl);
                DrawText(g,error?"نیاز به بررسی":details[i],702,y+24,148,24,12.5f,secondaryColor,false,Rtl);
            }
            DrawText(g,"3.7.2    /    WINDOWS x64",706,503,199,31,13,Color.White,true,ltr);
            DrawText(g,"FAST VIEWSHED    /    3.7.2",44,24,296,27,13,Teal,true,ltr);
            DrawText(g,"نصب آفلاین",414,20,218,32,15,Teal,true,Rtl);
            if(page==0 || page>=2)Surface(g,44,219,590,page==0?70:138,12,Paper);
            if(page==0) {
                foreach(int y in new[]{379,421}) {
                    Surface(g,599,y-12,25,25,13,Color.FromArgb(217,245,237));
                    DrawText(g,"✓",599,y-13,25,25,14,Teal,true,center);
                }
            }
            using(var rule=new Pen(Line,Math.Max(1,scale)))g.DrawLine(rule,0,U(469),U(Rail),U(469));
        }
        protected override void Dispose(bool disposing) {
            if(disposing){elapsed.Dispose();hints.Dispose();if(mark!=null)mark.Dispose();}
            base.Dispose(disposing);
        }
    }
}
