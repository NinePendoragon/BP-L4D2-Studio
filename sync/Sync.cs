// BP Sync · Windows player client. No executable content is requested from the server.
using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Collections.Generic;
using System.Net;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using Microsoft.Win32;

namespace BP {
    static class Keys {
        public static string Hex(byte[] data) { return BitConverter.ToString(data).Replace("-","").ToLowerInvariant(); }
        public static string Hash(string file) {
            using(var h=SHA256.Create()) using(var f=File.OpenRead(file)) return Hex(h.ComputeHash(f));
        }
        public static RSACryptoServiceProvider Provider() {
            var opts=new CspParameters(24){Flags=CspProviderFlags.CreateEphemeralKey};
            return new RSACryptoServiceProvider(2048,opts){PersistKeyInCsp=false};
        }
        // DER INTEGER and SEQUENCE for an OpenSSL-compatible PKCS#1 private key.
        static byte[] Der(byte tag,byte[] data) {
            if(tag==2) {
                data=data.SkipWhile(b=>b==0).ToArray();
                if(data.Length==0 || data[0]>=128) data=new byte[]{0}.Concat(data).ToArray();
            }
            int n=data.Length;
            var head=n<128 ? new byte[]{tag,(byte)n} : n<256 ? new byte[]{tag,129,(byte)n} : new byte[]{tag,130,(byte)(n>>8),(byte)n};
            return head.Concat(data).ToArray();
        }
        public static void Create() {
            using(var key=Provider()) {
                var p=key.ExportParameters(true);
                var fields=new[]{new byte[]{0},p.Modulus,p.Exponent,p.D,p.P,p.Q,p.DP,p.DQ,p.InverseQ};
                var bytes=Der(48,fields.SelectMany(b=>Der(2,b)).ToArray());
                using(var writer=new StreamWriter(new FileStream("private.pem",FileMode.CreateNew),Encoding.ASCII)) {
                    writer.WriteLine("-----BEGIN RSA PRIVATE KEY-----");
                    writer.WriteLine(Convert.ToBase64String(bytes,Base64FormattingOptions.InsertLineBreaks));
                    writer.WriteLine("-----END RSA PRIVATE KEY-----");
                }
                File.WriteAllText("public.txt",Hex(p.Modulus),Encoding.ASCII);
            }
        }
    }

    class Profile {
        public readonly string Address,Url,Id;
        public readonly byte[] Modulus;
        public Profile(string path) {
            var rows=File.ReadAllLines(path);
            IPAddress ip;
            ushort game,port;
            if(rows.Length!=4 || !IPAddress.TryParse(rows[0],out ip) || ip.ToString()!=rows[0] ||
               ip.AddressFamily!=System.Net.Sockets.AddressFamily.InterNetwork ||
               !ushort.TryParse(rows[1],out game) || game==0 || !ushort.TryParse(rows[2],out port) || port<1024 ||
               !Regex.IsMatch(rows[3],"^[0-9a-f]{512}$")) throw new InvalidDataException("服务器资料不完整，请重新解压服主发的压缩包。");
            Address=ip+":"+game;
            Url="http://"+ip+":"+port+"/";
            Modulus=Enumerable.Range(0,256).Select(i=>Convert.ToByte(rows[3].Substring(i*2,2),16)).ToArray();
            using(var h=SHA256.Create()) Id=Keys.Hex(h.ComputeHash(Encoding.ASCII.GetBytes(Address+rows[3]))).Substring(0,24);
        }
    }

    sealed class Manifest {
        public int format {get;set;}
        public string[] roles {get;set;}
        public string sha256 {get;set;}
        public object[][] parts {get;set;}
        public static Manifest Parse(Profile profile,byte[] input) {
            int n=Array.IndexOf(input,(byte)10);
            if(n!=344) throw new InvalidDataException("同步清单格式异常。");
            var sig=Convert.FromBase64String(Encoding.ASCII.GetString(input,0,n));
            var raw=input.Skip(n+1).ToArray();
            using(var rsa=Keys.Provider()) {
                rsa.ImportParameters(new RSAParameters{Modulus=profile.Modulus,Exponent=new byte[]{1,0,1}});
                if(!rsa.VerifyData(raw,CryptoConfig.MapNameToOID("SHA256"),sig))
                    throw new InvalidDataException("清单签名与本服不符。请向服主确认服务器资料。");
            }
            var data=new JavaScriptSerializer().Deserialize<Manifest>(Encoding.UTF8.GetString(raw));
            if((data.format!=1 && data.format!=2) || data.roles.Length<1 || data.roles.Length>32 || data.parts.Length<3 ||
               data.parts.Length>8192 || !Code(data.sha256)) throw new InvalidDataException("不支持的清单。");
            long total=0;
            foreach(var part in data.parts) {
                if(part.Length!=2 || !Code((string)part[0]) || !(part[1] is int) ||
                   (int)part[1]<0 || (int)part[1]>256*1024*1024) throw new InvalidDataException("资源大小或标识有误。");
                total+=(int)part[1];
            }
            if(total>1900L*1024*1024) throw new InvalidDataException("资源超出支持范围。");
            return data;
        }
        public static bool Code(string code) { return Regex.IsMatch(code,@"\A[a-f0-9]{64}\z"); }
    }

    static class Pak {
        static string Word(BinaryReader b) {
            var s=new StringBuilder();
            for(int i=0;i<1024;i++) {
                int c=b.ReadByte();
                if(c==0) return s.ToString();
                s.Append((char)c);
            }
            throw new InvalidDataException("VPK 路径太长。");
        }
        const string Model=@"models/survivors/bp[a-z2-7]{9}\.(?:mdl|phy|vvd|dx90\.vtx)";
        const string Asset=@"\A(?:"+Model+@"|materials/models/bpl4d2/bp[a-z2-7]{9}/[a-z0-9_]+\.(?:vmt|vtf)|sound/bpstudio/fastdl/[a-f0-9]{24}\.wav|sound/sound\.cache|addoninfo\.txt)\z";
        static readonly Regex Allowed=new Regex(Asset);
        static readonly Regex Old=new Regex(@"^models/survivors/bp(?:studio_\d\d|[a-z2-7]{9})\.mdl$|^scripts/vscripts/bpstudio/");
        static readonly Regex Cosmetics=new Regex(@"\A(?:models/weapons/arms/v_arms_(?:zoey|bill|francis|louis|(?:gambler|coach|mechanic|producer)_new)\.(?:mdl|vvd|dx90\.vtx)|materials/models/bp_hands/(?:bp\d\d|base_(?:zoey|bill|francis|louis|nick|coach|ellis|rochelle))\.vmt|materials/vgui/s_panel_(?:teenangst|namvet|biker|manager|gambler|coach|mechanic|producer)(?:_incap)?\.vmt|materials/vgui/s_panel_(?:teenangst|namvet|biker|manager|gambler|coach|mechanic|producer)(?:_incap)?\.vtf)\z");
        public static bool Check(string file,bool strict,bool combined=false) {
            using(var b=new BinaryReader(File.OpenRead(file))) {
                if(b.ReadUInt32()!=0x55aa1234) throw new InvalidDataException();
                uint version=b.ReadUInt32(),size=b.ReadUInt32();
                if((version!=1 && version!=2) || size>16777216 || size<1) throw new InvalidDataException();
                if(version==2) b.BaseStream.Position=28;
                long start=b.BaseStream.Position+size;
                if(start>b.BaseStream.Length) throw new InvalidDataException();
                var names=new HashSet<string>();
                bool model=false;
                string ext,dir,stem;
                while((ext=Word(b))!="") while((dir=Word(b))!="") while((stem=Word(b))!="") {
                    string key=((dir==" "?"":dir+"/")+stem+"."+ext).Replace('\\','/').ToLowerInvariant();
                    if(!strict && (Old.IsMatch(key) || key.StartsWith("materials/models/bp_hands/") || key.StartsWith("models/weapons/arms/v_arms_"))) return true;
                    b.ReadUInt32();
                    int pre=b.ReadUInt16(),archive=b.ReadUInt16();
                    long offset=b.ReadUInt32(),len=b.ReadUInt32();
                    if(b.ReadUInt16()!=65535 || b.BaseStream.Position+pre>start) throw new InvalidDataException();
                    if(strict && ((!Allowed.IsMatch(key) && !(combined && Cosmetics.IsMatch(key))) || !names.Add(key) || pre!=0 || archive!=32767 ||
                       start+offset+len>b.BaseStream.Length)) throw new InvalidDataException("玩家包含有不支持的文件，已取消安装。");
                    if(key.EndsWith(".mdl")) model=true;
                    b.BaseStream.Position+=pre;
                }
                if(strict && (b.BaseStream.Position!=start || !model)) throw new InvalidDataException("玩家包不完整。");
                return false;
            }
        }
        public static void Conflicts(string game,string managed) {
            string config=Path.Combine(game,"addonlist.txt");
            var off=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            if(File.Exists(config)) {
                foreach(Match m in Regex.Matches(File.ReadAllText(config),@"(?m)^\s*""([^""]+)""\s*""0"""))
                    off.Add(m.Groups[1].Value.Replace('\\','/'));
            }
            if(File.Exists(managed) && off.Contains(Path.GetFileName(managed))) throw new IOException("请先在游戏「附加内容」启用 BP Sync，再退出游戏重试。");
            var found=new List<string>();
            string addons=Path.Combine(game,"addons");
            foreach(string sub in new[]{"","workshop"}) {
                string dir=Path.Combine(addons,sub);
                if(!Directory.Exists(dir)) continue;
                foreach(string f in Directory.EnumerateFiles(dir,"*.vpk")) {
                    string rel=f.Substring(addons.Length+1).Replace('\\','/');
                    if(f.Equals(managed,StringComparison.OrdinalIgnoreCase) || off.Contains(rel)) continue;
                    try { if(Check(f,false)) found.Add(rel); }
                    catch(InvalidDataException) { if(Path.GetFileName(f).StartsWith("bp",StringComparison.OrdinalIgnoreCase)) found.Add(rel); }
                    catch(EndOfStreamException) { found.Add(rel); }
                }
            }
            if(found.Count>0) throw new IOException("请先停用以下旧 BP 包，或将手动包移出游戏目录，助手会保留原文件。\n"+String.Join("\n",found.Take(6)));
        }
    }

    class Client {
        public readonly Profile Server;
        public readonly string Home,Cache;
        public Manifest List;
        public long Missing;
        public List<object[]> Need=new List<object[]>();
        public Client(Profile server,string home) {
            Server=server;
            Home=home;
            Cache=Path.Combine(home,server.Id,"cache");
            Directory.CreateDirectory(Cache);
        }
        void Get(string name,Stream dst,int max,Action<int> progress,CancellationToken token) {
            var request=(HttpWebRequest)WebRequest.Create(Server.Url+name);
            request.Proxy=null;
            request.Timeout=15000;
            request.ReadWriteTimeout=20000;
            request.AllowAutoRedirect=false;
            using(token.Register(request.Abort))
            using(var response=(HttpWebResponse)request.GetResponse()) {
                if(response.StatusCode!=HttpStatusCode.OK || response.ContentLength<1 ||
                   response.ContentLength>max || (name!="manifest" && response.ContentLength!=max))
                    throw new InvalidDataException("服务器响应大小有误，请重新检查。");
                using(var src=response.GetResponseStream()) {
                    byte[] buffer=new byte[65536];
                    long remaining=response.ContentLength;
                    while(remaining>0) {
                        token.ThrowIfCancellationRequested();
                        int n=src.Read(buffer,0,(int)Math.Min(buffer.Length,remaining));
                        if(n==0) throw new EndOfStreamException("下载中断，请重试。");
                        dst.Write(buffer,0,n);
                        remaining-=n;
                        if(progress!=null) progress(n);
                    }
                }
            }
        }
        public void Inspect(CancellationToken token) {
            List=null;
            Need.Clear();
            Missing=0;
            using(var ms=new MemoryStream()) {
                Get("manifest",ms,1001000,null,token);
                var next=Manifest.Parse(Server,ms.ToArray());
                var seen=new HashSet<string>();
                foreach(var part in next.parts) {
                    token.ThrowIfCancellationRequested();
                    string code=(string)part[0],path=Path.Combine(Cache,code);
                    if(!seen.Add(code)) continue;
                    if(!File.Exists(path) || new FileInfo(path).Length!=(int)part[1] || Keys.Hash(path)!=code) {
                        Need.Add(part);
                        Missing+=(int)part[1];
                    }
                }
                List=next;
            }
        }
        void Fetch(object[] part,Action<int> progress,CancellationToken token) {
            string code=(string)part[0],path=Path.Combine(Cache,code),temp=path+".part";
            try {
                using(var output=new FileStream(temp,FileMode.Create,FileAccess.Write,FileShare.None))
                    Get(code,output,(int)part[1],progress,token);
                if(Keys.Hash(temp)!=code) throw new IOException("资源校验失败，请重试。");
                if(File.Exists(path)) File.Delete(path);
                File.Move(temp,path);
            } finally { File.Delete(temp); }
        }
        static string PathId(string game) {
            using(var h=SHA256.Create()) return Keys.Hex(h.ComputeHash(Encoding.UTF8.GetBytes(Path.GetFullPath(game).ToLowerInvariant())));
        }
        public static void Closed() {
            if(Process.GetProcessesByName("left4dead2").Length>0) throw new IOException("请先退出求生之路 2，避免游戏占用文件。");
        }
        public void Apply(string game,bool sync,Action<long,long> progress,CancellationToken token) {
            Closed();
            if(!File.Exists(Path.Combine(game,"gameinfo.txt")) || !File.Exists(Path.Combine(game,"..","left4dead2.exe")))
                throw new IOException("请选择包含 left4dead2.exe 的游戏根目录。");
            string addons=Path.Combine(game,"addons");
            Directory.CreateDirectory(addons);
            string target=Path.Combine(addons,"bp-sync.vpk"),receipt=Path.Combine(Home,PathId(game)+".managed");
            string before=File.Exists(target)?Keys.Hash(target):"";
            if(before!="" && (!File.Exists(receipt) || !File.ReadAllLines(receipt).Contains(before)))
                throw new IOException("bp-sync.vpk 不是助手管理的版本。请先手动备份并移走它。");
            if(!sync) {
                if(before!="") File.Delete(target);
                File.Delete(receipt);
                return;
            }
            Pak.Conflicts(game,target);
            long got=0;
            var options=new ParallelOptions{MaxDegreeOfParallelism=4,CancellationToken=token};
            Parallel.ForEach(Need,options,part=>Fetch(part,n=>progress(Interlocked.Add(ref got,n),Missing),token));
            token.ThrowIfCancellationRequested();
            progress(Missing,Missing);
            if(before!=List.sha256) {
                string tmp=target+"."+Guid.NewGuid().ToString("N")+".part";
                try {
                    if(List.format==2) {
                        var ids=new HashSet<string>(List.parts.Skip(1).Select(p=>(string)p[0]));
                        Hands.Compose(Path.GetDirectoryName(game),Path.Combine(Cache,(string)List.parts[0][0]),tmp,Cache,ids,token);
                    } else using(var output=File.Create(tmp)) foreach(var part in List.parts) {
                        token.ThrowIfCancellationRequested();
                        using(var input=File.OpenRead(Path.Combine(Cache,(string)part[0]))) input.CopyTo(output);
                    }
                    if(Keys.Hash(tmp)!=List.sha256) throw new IOException("合并校验失败，原有资源保持不变。");
                    Pak.Check(tmp,true,List.format==2);
                    token.ThrowIfCancellationRequested();
                    Closed();
                    if(before!="" && Keys.Hash(target)!=before) throw new IOException("游戏文件已变化，请重试。");
                    File.WriteAllLines(receipt,new[]{before,List.sha256});
                    if(before=="") File.Move(tmp,target);
                    else File.Replace(tmp,target,null);
                } finally { File.Delete(tmp); }
            }
            File.WriteAllText(receipt,List.sha256);
            var keep=new HashSet<string>(List.parts.Select(p=>(string)p[0]));
            foreach(string f in Directory.EnumerateFiles(Cache)) {
                string name=Path.GetFileName(f);
                if(Manifest.Code(name) && !keep.Contains(name)) File.Delete(f);
            }
        }
        public static string FindGame() {
            string steam=Registry.GetValue(@"HKEY_CURRENT_USER\Software\Valve\Steam","SteamPath","") as string;
            if(String.IsNullOrEmpty(steam)) return "";
            var libs=new List<string>{steam};
            string file=Path.Combine(steam,"steamapps","libraryfolders.vdf");
            if(File.Exists(file)) foreach(Match m in Regex.Matches(File.ReadAllText(file),@"""path""\s*""([^""]+)"""))
                libs.Add(m.Groups[1].Value.Replace(@"\\",@"\"));
            foreach(string lib in libs) {
                string path=Path.GetFullPath(Path.Combine(lib,"steamapps","common","Left 4 Dead 2"));
                if(File.Exists(Path.Combine(path,"left4dead2.exe"))) return path;
            }
            return "";
        }
    }
}
