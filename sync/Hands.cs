// BP Studio optional hands. Read installed game data locally and write only
// the validated, assembled add-on next to the player tool. No network or game writes.
using System;
using System.IO;
using System.IO.Compression;
using System.Text.RegularExpressions;
using System.Security.Cryptography;
using System.Windows.Forms;

namespace BP {
    static class Hands {
        static string Read(ZipArchive z,string name) {
            var entry=z.GetEntry(name);
            if(entry==null || entry.Length>1048576) throw new InvalidDataException(name);
            using(var text=new StreamReader(entry.Open())) return text.ReadToEnd();
        }
        static void Append(Stream dst,Stream src,long size) {
            if(size<1 || dst.Length+size>1900L*1024*1024) throw new InvalidDataException("资源包大小异常");
            byte[] buf=new byte[32768];
            while(size>0) {
                int n=src.Read(buf,0,(int)Math.Min(buf.Length,size));
                if(n==0) throw new EndOfStreamException();
                dst.Write(buf,0,n);
                size-=n;
            }
        }
        internal static void Compose(string game,string recipe,string temp,string cache,
                System.Collections.Generic.HashSet<string> allowed,System.Threading.CancellationToken token) {
                using(var input=File.OpenRead(recipe))
                using(var z=new ZipArchive(input,ZipArchiveMode.Read))
                using(var dst=new FileStream(temp,FileMode.CreateNew,FileAccess.ReadWrite)) {
                    foreach(string line in Read(z,"layout.txt").Split(new[]{'\n'},StringSplitOptions.RemoveEmptyEntries)) {
                        token.ThrowIfCancellationRequested();
                        if(Regex.IsMatch(line,@"\A[0-9a-f]{64}\z")) {
                            var e=z.GetEntry(line);
                            if(e!=null) {
                                using(var f=e.Open()) Append(dst,f,e.Length);
                            } else {
                                if(cache==null || !allowed.Contains(line)) throw new InvalidDataException("缺少本服资源");
                                using(var f=File.OpenRead(Path.Combine(cache,line))) Append(dst,f,f.Length);
                            }
                        } else {
                            var match=Regex.Match(line,@"\A((?:update|left4dead2(?:_dlc[123])?)/pak01_(?:[0-9]{3}|dir)\.vpk) ([0-9]+) ([0-9]+)\z");
                            if(!match.Success) throw new InvalidDataException("不支持的游戏路径");
                            using(var f=File.OpenRead(Path.Combine(game,match.Groups[1].Value))) {
                                f.Position=long.Parse(match.Groups[2].Value);
                                Append(dst,f,long.Parse(match.Groups[3].Value));
                            }
                        }
                    }
                    dst.Position=0;
                    using(var sha=SHA256.Create()) {
                        string actual=BitConverter.ToString(sha.ComputeHash(dst)).Replace("-","").ToLowerInvariant();
                        if(Read(z,"sha256.txt").Trim()!=actual)
                            throw new InvalidDataException("游戏版本或手臂数据不匹配，未生成文件。");
                    }
                }
        }
        static string Assemble(string game) {
            string root=AppDomain.CurrentDomain.BaseDirectory;
            if(!File.Exists(Path.Combine(game,"left4dead2.exe"))) throw new IOException("请选择包含 left4dead2.exe 的目录。");
            string dest=Path.Combine(root,File.Exists(Path.Combine(root,"single.txt"))?"bp-sync.vpk":"BP-Hands.vpk");
            if(File.Exists(dest)) throw new IOException("已经有目标 VPK，请先移走旧文件。");
            string temp=Path.Combine(root,Guid.NewGuid().ToString("N")+".tmp");
            try {
                Compose(game,Path.Combine(root,"BP-Hands.data"),temp,null,null,System.Threading.CancellationToken.None);
                File.Move(temp,dest);
                return dest;
            } finally { if(File.Exists(temp)) File.Delete(temp); }
        }
        [STAThread] static int Main(string[] args) {
            try {
                string game;
                if(args.Length==1) game=args[0];
                else using(var picker=new OpenFileDialog()) {
                    picker.Title="选择求生之路 2 的 left4dead2.exe";
                    picker.Filter="Left 4 Dead 2|left4dead2.exe";
                    if(picker.ShowDialog()!=DialogResult.OK) return 1;
                    game=Path.GetDirectoryName(picker.FileName);
                }
                string path=Assemble(game);
                if(args.Length==0) MessageBox.Show("已生成 "+path+"\n退出游戏，放入 left4dead2\\addons。整合版请先移走旧 BP 包，停用其他手臂替换。","BP Hands");
                return 0;
            } catch(Exception e) {
                if(args.Length==0) MessageBox.Show(e.Message,"BP Hands",MessageBoxButtons.OK,MessageBoxIcon.Error);
                return 2;
            }
        }
    }
}
