@echo off
setlocal
pushd "%~dp0" || exit /b 1
"%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /codepage:65001 /target:winexe /platform:x64 /optimize+ /reference:System.Web.Extensions.dll /reference:System.IO.Compression.dll /main:BP.Program /out:BP-Sync.exe Sync.cs Window.cs Hands.cs
set "status=%errorlevel%"
popd
exit /b %status%
