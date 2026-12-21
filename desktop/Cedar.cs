using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using System.Drawing;
using System.Runtime.InteropServices;

class Cedar {
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd,int mode);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr hwnd);
    static IntPtr window;
    static string root = Directory.Exists(Path.Combine(Application.StartupPath,".venv"))
        ? Application.StartupPath : @"C:\LocalAI";
    static string log;
    static readonly object sync=new object();
    static void Write(string line) {
        if(String.IsNullOrWhiteSpace(line)) return;
        lock(sync) {
            try { File.AppendAllText(log,DateTime.Now.ToString("s")+" "+line+Environment.NewLine); }
            catch(IOException) {} catch(UnauthorizedAccessException) {}
        }
    }
    static void Shortcut() {
        string path=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"Cedar.lnk");
        if(File.Exists(path)) return;
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link=shell.CreateShortcut(path);
        link.TargetPath=Application.ExecutablePath;
        link.WorkingDirectory=Application.StartupPath;
        link.Description="Open Cedar on demand";
        link.Save();
    }
    static int Run(bool check,EventWaitHandle signal) {
        string python=Path.Combine(root,@".venv\Scripts\python.exe");
        if(!File.Exists(python)) throw new Exception("Cedar installation not found in "+root);
        Directory.CreateDirectory(Path.Combine(root,"data"));
        log=check ? Path.Combine(Path.GetTempPath(),"Cedar-check.log") : Path.Combine(root,@"data\desktop.log");
        string source;
        using(var s=Assembly.GetExecutingAssembly().GetManifestResourceStream("host.py"))
        using(var r=new StreamReader(s)) source=r.ReadToEnd();
        if(source.Contains("\"")) throw new Exception("Invalid embedded source.");
        var info=new ProcessStartInfo(python,"-u -c \""+source+"\""+(check?" --check":"")){
            WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true,
            RedirectStandardError=true,RedirectStandardOutput=true};
        using(var process=new Process{StartInfo=info})
        using(var splash=new Form()){
            splash.Text="Cedar"; splash.StartPosition=FormStartPosition.CenterScreen;
            splash.FormBorderStyle=FormBorderStyle.FixedDialog; splash.ControlBox=false;
            splash.BackColor=Color.FromArgb(14,31,39); splash.ClientSize=new Size(350,108);
            splash.Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            splash.Controls.Add(new Label{Text="Starting Cedar...",Dock=DockStyle.Fill,
                Font=new Font("Segoe UI",16),ForeColor=Color.FromArgb(160,232,204),
                TextAlign=ContentAlignment.MiddleCenter});
            if(!check){splash.Show(); splash.Refresh();}
            process.ErrorDataReceived+=(s,e)=>Write(e.Data);
            process.OutputDataReceived+=(s,e)=>{
                if(e.Data!=null && e.Data.StartsWith("WINDOW "))
                    window=new IntPtr(long.Parse(e.Data.Substring(7)));
                else Write(e.Data);
            };
            process.Start(); process.BeginErrorReadLine(); process.BeginOutputReadLine();
            if(!check) try{Shortcut();} catch(Exception ex){Write(ex.Message);}
            bool hidden=false;
            while(!process.WaitForExit(hidden?400:80)){
                if(!hidden && window!=IntPtr.Zero){splash.Hide();hidden=true;}
                if(signal.WaitOne(0) && window!=IntPtr.Zero){
                    if(IsIconic(window)) ShowWindow(window,9);
                    SetForegroundWindow(window);
                }
                Application.DoEvents();
            }
            process.WaitForExit();
            if(process.ExitCode!=0 && !check)
                MessageBox.Show("Cedar could not run. See "+log,"Cedar");
            return process.ExitCode;
        }
    }
    [STAThread] static int Main(string[] args) {
        bool check=args.Length==1 && args[0]=="--check";
        try {
            bool first;
            using(var signal=new EventWaitHandle(false,EventResetMode.AutoReset,@"Local\CedarDesktopOpen",out first)){
                if(!first){if(!check)signal.Set();return check?2:0;}
                Application.EnableVisualStyles();
                return Run(check,signal);
            }
        } catch(Exception e) {if(!check)MessageBox.Show(e.Message,"Cedar");else File.WriteAllText(Path.Combine(Path.GetTempPath(),"Cedar-check.log"),e.ToString());return 1;}
    }
}