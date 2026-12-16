// SPDX-License-Identifier: GPL-3.0-only
// Compile this variant instead of the global downloader for a mixed room.
#pragma semicolon 1
#pragma newdecls required
#include <sourcemod>
#include <sdktools>
#include <safeproxy>

#define BP_VIEW
bool preload;
bool syncClient;
int roleCount;
char site[212];
char names[33][112];
int models[33];
bool opted[MAXPLAYERS+1];
bool warned[MAXPLAYERS+1];
int chosen[MAXPLAYERS+1];
int sent[MAXPLAYERS+1][MAXPLAYERS+1];

#include "bp_fastdl.sp"

void StartView() {
    RegConsoleCmd("sm_bpsync", Sync, "Choose original or BP models on this client");
    RegConsoleCmd("sm_bp", SelectBP, "Select your BP model");
    AddNormalSoundHook(ViewSound);
    HookEvent("player_team", TeamChanged);
    HookEvent("player_spawn", Spawned);
}

void LoadView() {
    roleCount = 0;
    for (int n = 1; n <= 32; n++) models[n] = 0;
    for (int i = 1; i <= MaxClients; i++) ResetSlot(i);
    char line[256];
    BuildPath(Path_SM, line, sizeof(line), "configs/bp_view.txt");
    File list = OpenFile(line, "r");
    if (list == null || !list.ReadLine(line, sizeof(line)) || !list.ReadLine(site, sizeof(site)))
        SetFailState("Invalid configs/bp_view.txt");
    TrimString(line);
    TrimString(site);
    preload = StrEqual(line, "preload");
    syncClient = StrEqual(line, "sync");
    if (!preload && !syncClient && !StrEqual(line, "manual")) SetFailState("Unknown BP mode");
    char cols[3][112], path[128];
    while (list.ReadLine(line, sizeof(line))) {
        TrimString(line);
        if (line[0] == 0) continue;
        if (ExplodeString(line, "\t", cols, sizeof(cols), sizeof(cols[])) != 3)
            SetFailState("Malformed BP role");
        int n = StringToInt(cols[0]);
        Format(path, sizeof(path), "models/survivors/%s.mdl", cols[1]);
        if (n < 1 || n > 32 || models[n] || !IsAsset(path) || !FileExists(path, true))
            SetFailState("Role %d missing or repeated. Check server VPK and list", n);
        models[n] = PrecacheModel(path, true);
        if (models[n] <= 0) SetFailState("Could not precache %s", path);
        strcopy(names[n], sizeof(names[]), cols[2]);
        roleCount++;
    }
    delete list;
    if (!roleCount) SetFailState("Empty BP roster");
}

void ResetSlot(int i) {
    opted[i] = false;
    warned[i] = false;
    chosen[i] = 0;
    for (int j = 1; j <= MaxClients; j++) {
        sent[i][j] = 0;
        sent[j][i] = 0;
    }
}

public void OnClientPutInServer(int client) {
    ResetSlot(client);
    if (!IsFakeClient(client))
        CreateTimer(7.0, Welcome, GetClientUserId(client), TIMER_FLAG_NO_MAPCHANGE);
}

public Action Welcome(Handle timer, int uid) {
    int i = GetClientOfUserId(uid);
    if (i && IsClientInGame(i) && !opted[i])
        PrintToChat(i, "[BP] 默认显示原版。输入 !bpsync 选择是否显示 BP。");
    return Plugin_Stop;
}

// Server entities always keep their stock models. Only opted-in recipients
// get an override. Release only the entries installed by this plugin.
void UpdatePair(int actor, int viewer) {
    if (!IsClientInGame(viewer) || IsFakeClient(viewer) || !IsClientInGame(actor)) return;
    int next = (opted[viewer] && opted[actor] && GetClientTeam(actor) == 2) ? models[chosen[actor]] : 0;
    int previous = sent[actor][viewer];
    if (!next && !previous) return;
    if (previous) {
        int current;
        if (previous == next && SafeProxy_GetProp(actor, "m_nModelIndex", current, viewer) && current == next) return;
        // Only release this plugin's layer. Never overwrite another plugin's choice.
        SafeProxy_UnsetProp(actor, "m_nModelIndex", viewer);
        sent[actor][viewer] = 0;
    }
    if (!next) return;
    char base[PLATFORM_MAX_PATH];
    GetClientModel(actor, base, sizeof(base));
    if (StrContains(base, "models/survivors/survivor_", false) != 0 ||
        SafeProxy_HasProp(actor, "m_nModelIndex", viewer) || SafeProxy_HasProp(actor, "m_nModelIndex")) {
        if (!warned[viewer]) {
            PrintToChat(viewer, "[BP] 检测到其他换模效果，已跳过冲突的外观。可发 !bpsync off 退出。");
            LogMessage("BP skipped a model override for viewer %N, actor %N", viewer, actor);
            warned[viewer] = true;
        }
        return;
    }
    SafeProxy_SetProp(actor, "m_nModelIndex", next, viewer);
    sent[actor][viewer] = next;
}

void UpdateActor(int actor) {
    for (int i = 1; i <= MaxClients; i++) UpdatePair(actor, i);
    // Only engine-assigned entities and validated numeric roster slots reach VScript.
    char signal[144];
    Format(signal, sizeof(signal), "if (\"BPStudioAudioRC17\" in getroottable()) ::BPStudioAudioRC17.viewRole(self,%d)", chosen[actor]);
    SetVariantString(signal);
    AcceptEntityInput(actor, "RunScriptCode");
}

public void OnClientDisconnect(int client) {
    if (chosen[client] && IsClientInGame(client)) {
        chosen[client] = 0;
        UpdateActor(client);
    }
    ResetSlot(client);
}

public void TeamChanged(Event event, const char[] name, bool dontBroadcast) {
    int client = GetClientOfUserId(event.GetInt("userid"));
    if (client && IsClientInGame(client) && chosen[client] && event.GetInt("team") != 2) {
        chosen[client] = 0;
        UpdateActor(client);
    }
}

public void Spawned(Event event, const char[] name, bool dontBroadcast) {
    RequestFrame(Reapply, event.GetInt("userid"));
}

public void Reapply(any uid) {
    int actor = GetClientOfUserId(uid);
    if (actor && IsClientInGame(actor) && chosen[actor]) UpdateActor(actor);
}

public Action ViewSound(int clients[MAXPLAYERS], int &count, char sample[PLATFORM_MAX_PATH],
    int &entity, int &channel, float &volume, int &level, int &pitch, int &flags,
    char entry[PLATFORM_MAX_PATH], int &seed) {
    if (StrContains(sample, "bpstudio/fastdl/", false) == -1 &&
        StrContains(entry, "bpstudio/fastdl/", false) == -1) return Plugin_Continue;
    int n = 0;
    for (int i = 0; i < count; i++) {
        int c = clients[i];
        if (c > 0 && c <= MaxClients && opted[c]) clients[n++] = c;
    }
    if (!n) return Plugin_Stop;
    if (n == count) return Plugin_Continue;
    count = n;
    return Plugin_Changed;
}

void ShowList(int client, int page) {
    int total = (roleCount + 4) / 5;
    if (page < 1 || page > total) page = 1;
    PrintToChat(client, "[BP] !bp 0 恢复角色 | !bpsync 显示偏好 | %d/%d", page, total);
    int idx = 0;
    for (int n = 1; n <= 32; n++) {
        if (!models[n]) continue;
        if (idx / 5 == page - 1) PrintToChat(client, "[BP] !bp %d   %s", n, names[n]);
        idx++;
    }
    if (page < total) PrintToChat(client, "[BP] 下一页 !bp +%d", page+1);
}

void ChooseView(int client, bool enabled) {
    opted[client] = enabled;
    if (!enabled && chosen[client]) {
        chosen[client] = 0;
        UpdateActor(client);
    }
    for (int i = 1; i <= MaxClients; i++) UpdatePair(i, client);
    if (enabled) {
        PrintToChat(client, "[BP] 已开启。看到 ERROR 请发 !bpsync off。");
        ShowList(client, 1);
    } else PrintToChat(client, "[BP] 已恢复原版显示，已退出选角。");
}

public int ViewMenu(Menu menu, MenuAction action, int client, int item) {
    if (action == MenuAction_End) delete menu;
    else if (action == MenuAction_Select && IsClientInGame(client)) {
        if (item == 2) PrintToChat(client, "[BP] %s", site);
        else ChooseView(client, item == 1);
    }
    return 0;
}

public Action Sync(int client, int args) {
    if (!client || !IsClientInGame(client)) return Plugin_Handled;
    char arg[16];
    if (args) GetCmdArg(1, arg, sizeof(arg));
    if (StrEqual(arg,"off",false)) ChooseView(client, false);
    else if (StrEqual(arg,"on",false)) ChooseView(client, true);
    else {
        Menu menu = new Menu(ViewMenu);
        menu.SetTitle("BP 角色同步 · 当前%s", opted[client] ? "已开启" : "原版");
        menu.AddItem("off", "使用原版外观和声音");
        menu.AddItem("on", syncClient ? "助手已同步，开启 BP" : (preload ? "已下载，开启 BP" : "已装本服资源包，开启 BP"));
        menu.AddItem("web", syncClient ? "如何使用 BP Sync" : "查看资源网址和说明");
        menu.Display(client, 25);
    }
    return Plugin_Handled;
}

public Action SelectBP(int client, int args) {
    if (!client || !IsClientInGame(client)) return Plugin_Handled;
    char arg[128];
    GetCmdArgString(arg, sizeof(arg));
    StripQuotes(arg);
    TrimString(arg);
    if (!arg[0] || arg[0]=='+') {
        ShowList(client, arg[0]=='+' ? StringToInt(arg[1]) : 1);
        return Plugin_Handled;
    }
    if (!opted[client]) return Sync(client, 0);
    if (GetClientTeam(client)!=2 || !IsPlayerAlive(client)) {
        PrintToChat(client, "[BP] 请在幸存者存活时选角。");
        return Plugin_Handled;
    }
    int n;
    if (StringToIntEx(arg,n) != strlen(arg)) {
        n = -1;
        for (int i = 1; i <= 32; i++) {
            if (!models[i] || !StrEqual(arg,names[i])) continue;
            if (n != -1) {
                PrintToChat(client, "[BP] 重名角色请用编号。");
                return Plugin_Handled;
            }
            n = i;
        }
    }
    if (n < 0 || n > 32 || (n && !models[n])) {
        PrintToChat(client, "[BP] 未找到，输入 !bp 查看。");
        return Plugin_Handled;
    }
    chosen[client] = n;
    UpdateActor(client);
    if (n) PrintToChat(client, "[BP] 已选择 %s", names[n]);
    else PrintToChat(client, "[BP] 已恢复原模型。");
    return Plugin_Handled;
}
