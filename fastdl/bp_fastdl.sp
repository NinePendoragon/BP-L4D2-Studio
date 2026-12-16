// SPDX-License-Identifier: GPL-3.0-only
// Publish BP Studio's generated client resources only. Never send server scripts.
#pragma semicolon 1
#pragma newdecls required
#include <sourcemod>
#include <sdktools_stringtables>

public Plugin myinfo = {
#if defined BP_VIEW
    name = "BP Studio View", author = "BP L4D2 Studio",
    description = "BP per-player roster and optional models",
    version = "1.0.0-rc.27", url = ""
#else
    name = "BP Studio FastDL", author = "BP L4D2 Studio",
    description = "Registers versioned BP survivor assets at map start",
    version = "1.0.0-rc.21", url = ""
#endif
};

int registered;

public void OnPluginStart() {
#if defined BP_VIEW
    StartView();
#endif
    RegServerCmd("bp_fastdl_status", Status, "Print BP download registration status");
}

public Action Status(int args) {
    Report();
    return Plugin_Handled;
}

void Report() {
#if defined BP_VIEW
    PrintToServer("[BP View] roles=%d source=%s default=stock", roleCount, preload ? "FastDL" : (syncClient ? "BP Sync" : "opt-in VPK"));
    ReportCommands();
    if (!preload) return;
#endif
    ConVar url = FindConVar("sv_downloadurl");
    ConVar enabled = FindConVar("sv_allowdownload");
    char address[256];
    if (url != null) url.GetString(address, sizeof(address));
    PrintToServer("[BP FastDL] files=%d sv_allowdownload=%d URL=%s",
        registered, enabled != null && enabled.BoolValue, address[0] ? "set" : "missing");
}

public void OnConfigsExecuted() {
    Report();
}

bool HasSuffix(const char[] path, const char[] ext) {
    int i = strlen(path) - strlen(ext);
    return i > 0 && StrEqual(path[i], ext);
}

bool IsAsset(const char[] path) {
    int len = strlen(path);
    if (len >= 128 || StrContains(path, "..") != -1) return false;
    for (int i = 0; i < len; i++) {
        int c = path[i];
        if (!(c >= 'a' && c <= 'z') && !(c >= '0' && c <= '9') && c != '/' && c != '.' && c != '_') return false;
    }
    if (StrContains(path, "models/survivors/bp") == 0)
        return HasSuffix(path, ".mdl") || HasSuffix(path, ".vvd") || HasSuffix(path, ".dx90.vtx") || HasSuffix(path, ".phy");
    if (StrContains(path, "materials/models/bpl4d2/bp") == 0)
        return HasSuffix(path, ".vmt") || HasSuffix(path, ".vtf");
    return StrContains(path, "sound/bpstudio/fastdl/") == 0 && HasSuffix(path, ".wav");
}

public void OnMapStart() {
    registered = 0;
#if defined BP_VIEW
    LoadView();
    if (!preload) return;
#endif
    int table = FindStringTable("downloadables");
    if (table == INVALID_STRING_TABLE) {
        LogError("downloadables table unavailable");
        return;
    }
    char path[256];
    BuildPath(Path_SM, path, sizeof(path), "configs/bp_fastdl.txt");
    File list = OpenFile(path, "r");
    if (list == null || !list.ReadLine(path, sizeof(path))) {
        delete list;
        LogError("Missing or empty configs/bp_fastdl.txt");
        return;
    }
    int expected = StringToInt(path);
    int max = GetStringTableMaxStrings(table);
    ArrayList missing = new ArrayList(ByteCountToCells(128));
    int count = 0;
    while (list.ReadLine(path, sizeof(path))) {
        TrimString(path);
        if (!path[0]) continue;
        if (!IsAsset(path) || !FileExists(path, true) || ++count > max) {
            LogError("Missing or invalid asset, or full downloadables table: %s", path);
            delete missing;
            delete list;
            return;
        }
        if (FindStringIndex(table, path) == INVALID_STRING_INDEX) missing.PushString(path);
    }
    delete list;
    if (count < 1 || count != expected || GetStringTableNumStrings(table) + missing.Length > max) {
        LogError("Manifest mismatch or insufficient table capacity (%d/%d, free %d). Check files or export without audio.",
            count, expected, max - GetStringTableNumStrings(table));
        delete missing;
        return;
    }
    for (int i = 0; i < missing.Length; i++) {
        missing.GetString(i, path, sizeof(path));
        AddFileToDownloadsTable(path);
    }
    delete missing;
    registered = count;
    PrintToServer("[BP FastDL] registered %d files", registered);
}
