using System;
using System.Drawing;
using System.IO;
using System.Net;
using System.Windows.Forms;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;

namespace BP {
    class Window:Form {
        readonly Client client;
        readonly string prefs;
        readonly Color ink=Color.FromArgb(23,43,72), accent=Color.FromArgb(30,85,196);
        readonly Label result=new Label(),note=new Label();
        readonly TextBox path=new TextBox(),roles=new TextBox();
        readonly ProgressBar bar=new ProgressBar();
        readonly Button retry=new Button(),sync=new Button(),stock=new Button(),pick=new Button();
        readonly CheckBox remember=new CheckBox();
        CancellationTokenSource job;
        bool checking,ready;

        T Add<T>(T c,string text,int x,int y,int w,int h) where T:Control {
            c.Text=text;
            c.SetBounds(x,y,w,h);
            Controls.Add(c);
            return c;
        }
        Button ActionButton(Button b,string text,int x,int y,int w,bool blue) {
            Add(b,text,x,y,w,36);
            b.FlatStyle=FlatStyle.Flat;
            b.FlatAppearance.BorderSize=blue?0:1;
            b.FlatAppearance.BorderColor=Color.FromArgb(185,201,220);
            b.ForeColor=blue?Color.White:ink;
            b.BackColor=blue?accent:Color.White;
            b.Cursor=Cursors.Hand;
            return b;
        }
        public Window(Client c) {
            client=c;
            prefs=Path.Combine(c.Home,c.Server.Id,"choice.txt");
            Text="BP Sync  ·  求生之路 2";
            Font=new Font("Microsoft YaHei UI",10);
            BackColor=Color.FromArgb(244,247,252);
            ForeColor=ink;
            StartPosition=FormStartPosition.CenterScreen;
            FormBorderStyle=FormBorderStyle.FixedSingle;
            MaximizeBox=false;
            AutoScaleDimensions=new SizeF(96,96);
            AutoScaleMode=AutoScaleMode.Dpi;
            ClientSize=new Size(572,466);
            var title=Add(new Label(),"    BP Sync     /     角色同步",0,0,572,68);
            title.Font=new Font(Font.FontFamily,16,FontStyle.Bold);
            title.TextAlign=ContentAlignment.MiddleLeft;
            title.BackColor=ink;
            title.ForeColor=Color.White;
            var addr=Add(new Label(),c.Server.Address,300,0,247,68);
            addr.TextAlign=ContentAlignment.MiddleRight;
            addr.BackColor=ink;
            addr.ForeColor=Color.LightBlue;
            addr.BringToFront();
            Add(result,"等待检查",24,92,414,32).Font=new Font(Font.FontFamily,12,FontStyle.Bold);
            ActionButton(retry,"重新检查",442,84,106,false).Click+=delegate{ Run(0); };
            Add(roles,"",24,129,524,69);
            roles.Multiline=true;
            roles.ReadOnly=true;
            roles.TabStop=false;
            roles.BackColor=Color.White;
            roles.ScrollBars=ScrollBars.Vertical;
            roles.BorderStyle=BorderStyle.None;
            Add(bar,"",24,210,524,8);
            Add(new Label(),"游戏目录",24,238,150,25);
            Add(path,"",24,267,424,30);
            ActionButton(pick,"选择目录",456,261,92,false).Click+=delegate{
                using(var dlg=new FolderBrowserDialog{Description="选择包含 left4dead2.exe 的文件夹",SelectedPath=path.Text})
                    if(dlg.ShowDialog()==DialogResult.OK) path.Text=dlg.SelectedPath;
            };
            Add(remember,"记住本服选择",24,316,164,28);
            ActionButton(stock,"原版进入",201,311,140,false).Click+=delegate{ Run(1); };
            ActionButton(sync,"同步并进入游戏",352,311,196,true).Click+=delegate{ Run(2); };
            Add(note,"",24,372,524,79);
            note.ForeColor=Color.FromArgb(57,85,122);
            path.Text=Client.FindGame();
            string pref="sync";
            if(File.Exists(prefs)) {
                var rows=File.ReadAllLines(prefs);
                if(rows.Length>0 && rows[0]!="ask") { remember.Checked=true; pref=rows[0]; }
                if(rows.Length>1 && Directory.Exists(rows[1])) path.Text=rows[1];
            }
            AcceptButton=pref=="stock"?stock:sync;
            Shown+=delegate{
                if(pref=="stock") {
                    result.Text="本服偏好  ·  原版进入";
                    roles.Text="尚未连接同步服务。想使用 BP 时点「重新检查」。";
                    note.Text="原版进入只移除助手管理的包，保留缓存和你的其他 MOD。";
                    sync.Enabled=false;
                    stock.Focus();
                } else Run(0);
            };
            FormClosing+=delegate(object s,FormClosingEventArgs e) {
                if(job!=null) { job.Cancel(); e.Cancel=true; }
            };
        }
        static string SizeText(long bytes) { return (bytes/1048576d).ToString("0.00")+" MiB"; }
        void Busy(bool busy) {
            sync.Enabled=ready && !busy;
            path.Enabled=remember.Enabled=pick.Enabled=!busy;
            stock.Enabled=!busy || checking;
            retry.Text=busy?"取消":"重新检查";
        }
        async void Run(int mode) {
            if(job!=null) {
                job.Cancel();
                if(mode==1 && checking) {
                    stock.Enabled=false;
                    while(job!=null) await Task.Delay(50);
                    if(!IsDisposed) Run(1);
                }
                return;
            }
            checking=mode==0;
            job=new CancellationTokenSource();
            var token=job.Token;
            ready=false;
            Busy(true);
            bar.Value=0;
            string root=path.Text.Trim();
            bool use=mode==2;
            try {
                if(mode!=1) {
                    result.Text="正在核对服务器清单和本地缓存…";
                    note.Text="只向本服请求清单和资源。检查期间也可以选择原版进入。";
                    await Task.Run(()=>client.Inspect(token));
                    token.ThrowIfCancellationRequested();
                    result.Text=client.List.roles.Length+" 个角色    ·    "+(client.Missing==0?"资源已缓存":"需下载 "+SizeText(client.Missing));
                    roles.Text=String.Join("     /     ",client.List.roles);
                    note.Text="同步完成后会通过 Steam 连接。进图发 !bpsync 开启显示，发 !bp 查看名单。\r\n原版进入只移除助手管理的包，保留缓存和其他 MOD。";
                    ready=true;
                    if(checking) return;
                }
                if(root=="") throw new IOException("请选择游戏根目录。");
                result.Text=use?"正在检查冲突并准备资源…":"正在切换到原版…";
                long last=-1;
                Action<long,long> show=(got,total)=>{
                    int pct=total==0?100:(int)(got*100/total);
                    if(Interlocked.Exchange(ref last,pct)==pct) return;
                    BeginInvoke(new Action(delegate{
                        if(token.IsCancellationRequested || job==null) return;
                        bar.Value=Math.Max(bar.Value,pct);
                        result.Text=pct==100?"校验并安装资源…":"正在同步    "+SizeText(got)+"  /  "+SizeText(total);
                    }));
                };
                await Task.Run(()=>client.Apply(Path.Combine(root,"left4dead2"),use,show,token));
                token.ThrowIfCancellationRequested();
                File.WriteAllLines(prefs,new[]{remember.Checked?(use?"sync":"stock"):"ask",root});
                Process.Start(new ProcessStartInfo("steam://connect/"+client.Server.Address){UseShellExecute=true});
                result.Text="已请求 Steam 连接服务器";
                note.Text=use?"进图发 !bpsync 选择开启，再发 !bp 查看角色。遇到显示问题发 !bpsync off。":"本次默认显示原版。其他本地 MOD 仍然有效。";
                bar.Value=100;
            } catch(Exception e) {
                Exception exc=e.GetBaseException();
                result.Text=token.IsCancellationRequested?"已取消":"未完成，可重新检查";
                note.Text=token.IsCancellationRequested?"已验证的缓存会保留。":exc is WebException?"无法连接同步服务。可重试、联系服主或原版进入。":exc.Message;
                if(!checking && !token.IsCancellationRequested) MessageBox.Show(this,note.Text,Text,MessageBoxButtons.OK,MessageBoxIcon.Information);
            } finally {
                job.Dispose();
                job=null;
                Busy(false);
                if(checking && ready) sync.Focus();
            }
        }
    }

    static class Program {
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        static extern bool SetProcessDPIAware();
        [STAThread]
        static int Main(string[] args) {
            if(args.Length==1 && args[0]=="--setup") {
                try { Keys.Create(); return 0; } catch { return 2; }
            }
            SetProcessDPIAware();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            ServicePointManager.DefaultConnectionLimit=6;
            try {
                bool first;
                using(var mutex=new Mutex(true,@"Local\BPStudioSyncClient",out first)) {
                    if(!first) throw new Exception("请先关闭已打开的 BP Sync。");
                    var profile=new Profile(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"BP-Server.txt"));
                    var home=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"BPStudio","Sync");
                    Application.Run(new Window(new Client(profile,home)));
                }
                return 0;
            } catch(Exception ex) {
                MessageBox.Show("请完整解压服主发来的 BP-Players.zip。\n"+ex.Message,"BP Sync");
                return 1;
            }
        }
    }
}
