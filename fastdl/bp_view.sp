// SPDX-License-Identifier: GPL-3.0-only
// Compile this variant instead of the global downloader for a mixed room.
#pragma semicolon 1
#pragma newdecls required
#include <sourcemod>
#include <sdktools>
#include <safeproxy>
#include <sdkhooks>

#define BP_VIEW
// Optional cosmetic selector. Never change the server cvars. With roll
// disabled the speed is unused. Restore the server value on every exit.
ConVar rollSpeed, rollAngle;
bool handSlot[33], signalled[MAXPLAYERS+1], handsDisabled[MAXPLAYERS+1];
char assetName[33][32];
int handCount, rigCount, voiceDrops, restored, voiceEvents, voiceMuted, gunEvents;
bool muteVoice[MAXPLAYERS+1], preferenceReady[MAXPLAYERS+1], edited[MAXPLAYERS+1];
float refreshUntil[MAXPLAYERS+1], refreshAgain[MAXPLAYERS+1];
StringMap preferences;
char rosterKey[1152];
int rigModel[33][8], panelIndex[33], panelCount;
static const char survivorSlots[][] = {"teenangst","namvet","biker","manager","producer","mechanic","gambler","coach"};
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

// SourceMod normally dispatches chat triggers synchronously after say.
// Keep a one-frame fallback for servers with custom triggers or command filters.
enum BPRequest { NoRequest, RosterRequest, SyncRequest, HandsRequest, VoiceRequest, RefreshRequest, StatusRequest }
BPRequest pending[MAXPLAYERS+1];
char pendingArg[MAXPLAYERS+1][128];
int chatSeen, clientCommands, directCalls, fallbackCalls, listCalls;

#include "bp_fastdl.sp"

// Store the human's choice on the human. An idle bot gets a temporary mirror.
// Serial numbers prevent a re-used client slot from inheriting the mirror.
int idleSerial[MAXPLAYERS+1], idleMiss[MAXPLAYERS+1];
int legsRef[MAXPLAYERS+1], legsModel[MAXPLAYERS+1];
int stateRepairs, idleTransfers, legsApplied;
bool tracking;

// Death creates a separate network entity. Pair new bodies with a recent
// death in either event order, then retain that appearance until removal.
int corpseRef[MAXPLAYERS+1], corpseModel[MAXPLAYERS+1];
int deathType[MAXPLAYERS+1], deathModel[MAXPLAYERS+1];
float corpseBorn[MAXPLAYERS+1], deathTime[MAXPLAYERS+1], deathOrigin[MAXPLAYERS+1][3];
bool corpseSent[MAXPLAYERS+1][MAXPLAYERS+1];

void ClearCorpse(int row) {
    if (!corpseRef[row]) return;
    int ent=EntRefToEntIndex(corpseRef[row]);
    for (int v=1; v<=MaxClients; v++) {
        if (corpseSent[row][v] && ent>MaxClients && IsValidEntity(ent) && IsClientInGame(v))
            SafeProxy_UnsetProp(ent,"m_nModelIndex",v);
        corpseSent[row][v]=false;
    }
    corpseRef[row]=corpseModel[row]=0;
}

public void OnEntityCreated(int entity, const char[] classname) {
    if (!tracking || entity<=MaxClients || !StrEqual(classname,"survivor_death_model")) return;
    for (int row=1; row<=MaxClients; row++) {
        if (corpseRef[row] && EntRefToEntIndex(corpseRef[row])!=INVALID_ENT_REFERENCE) continue;
        ClearCorpse(row);
        corpseRef[row]=EntIndexToEntRef(entity);
        corpseBorn[row]=GetGameTime();
        RequestFrame(RefreshCorpses);
        return;
    }
}

public void RememberDeath(Event event, const char[] name, bool dontBroadcast) {
    int actor=GetClientOfUserId(event.GetInt("userid"));
    if (!tracking || !actor || !IsClientInGame(actor) || GetClientTeam(actor)!=2) return;
    int slot=ActorSlot(actor);
    if (slot<0) return;
    int n=chosen[actor];
    // Record stock deaths too, so a duplicate survivor near a BP player
    // cannot accidentally inherit the BP appearance.
    deathModel[actor]=n && opted[actor] ? (rigModel[n][slot] ? rigModel[n][slot] : models[n]) : -1;
    deathType[actor]=GetEntProp(actor,Prop_Send,"m_survivorCharacter");
    GetClientAbsOrigin(actor,deathOrigin[actor]);
    deathTime[actor]=GetGameTime();
    RequestFrame(RefreshCorpses);
}

public void RefreshCorpses(any unused) {
    if (!tracking) return;
    for (int row=1; row<=MaxClients; row++) {
        if (!corpseRef[row]) continue;
        int ent=EntRefToEntIndex(corpseRef[row]);
        if (ent<=MaxClients || !IsValidEntity(ent)) {
            ClearCorpse(row);
            continue;
        }
        if (!corpseModel[row]) {
            if (GetGameTime()-corpseBorn[row]>1.5) {
                ClearCorpse(row);
                continue;
            }
            if (!HasEntProp(ent,Prop_Send,"m_nCharacterType") || !HasEntProp(ent,Prop_Send,"m_nModelIndex")
                || !HasEntProp(ent,Prop_Send,"m_vecOrigin")) continue;
            int type=GetEntProp(ent,Prop_Send,"m_nCharacterType");
            float pos[3], best=96.0;
            GetEntPropVector(ent,Prop_Send,"m_vecOrigin",pos);
            int actor;
            for (int i=1; i<=MaxClients; i++) {
                if (!deathModel[i] || deathType[i]!=type || FloatAbs(deathTime[i]-corpseBorn[row])>1.0) continue;
                float distance=GetVectorDistance(pos,deathOrigin[i]);
                if (distance<best) {
                    actor=i;
                    best=distance;
                }
            }
            if (!actor) continue;
            corpseModel[row]=deathModel[actor];
            deathModel[actor]=0;
            if (corpseModel[row]<0) {
                ClearCorpse(row);
                continue;
            }
        }
        for (int v=1; v<=MaxClients; v++) {
            if (!IsClientInGame(v) || IsFakeClient(v)) continue;
            if (corpseSent[row][v]) {
                int current;
                if (opted[v] && SafeProxy_GetProp(ent,"m_nModelIndex",current,v) && current==corpseModel[row]) continue;
                SafeProxy_UnsetProp(ent,"m_nModelIndex",v);
                corpseSent[row][v]=false;
            }
            if (!opted[v] || SafeProxy_HasProp(ent,"m_nModelIndex",v) || SafeProxy_HasProp(ent,"m_nModelIndex")) continue;
            SafeProxy_SetProp(ent,"m_nModelIndex",corpseModel[row],v);
            corpseSent[row][v]=true;
        }
    }
}

void StartTracking() {
    tracking=true;
    stateRepairs=idleTransfers=legsApplied=0;
    CreateTimer(0.5, MaintainView, _, TIMER_REPEAT|TIMER_FLAG_NO_MAPCHANGE);
}

int BodyOwner(int ent) {
    // Survivor Legs uses an intermediate info_target to suppress the glow.
    if (ent<=MaxClients || !IsValidEntity(ent) ||
        !HasEntProp(ent,Prop_Data,"m_hMoveParent") ||
        !HasEntProp(ent,Prop_Data,"m_spawnflags") ||
        (GetEntProp(ent,Prop_Data,"m_spawnflags") & 384)!=384) return 0;
    int anchor=GetEntPropEnt(ent,Prop_Data,"m_hMoveParent");
    if (anchor<=MaxClients || !IsValidEntity(anchor)) return 0;
    char classname[48];
    GetEntityClassname(anchor,classname,sizeof(classname));
    if (!StrEqual(classname,"info_target")) return 0;
    int owner=GetEntPropEnt(anchor,Prop_Data,"m_hMoveParent");
    if (owner<1 || owner>MaxClients || !IsClientInGame(owner) || IsFakeClient(owner)) return 0;
    if (!HasEntProp(ent,Prop_Send,"m_nModelIndex")) return 0;
    if (GetEntProp(ent,Prop_Send,"m_nModelIndex")!=GetEntProp(owner,Prop_Send,"m_nModelIndex")) return 0;
    return owner;
}

void ReleaseBody(int owner) {
    if (legsModel[owner] && IsClientInGame(owner)) {
        int ent=EntRefToEntIndex(legsRef[owner]);
        if (ent>MaxClients && IsValidEntity(ent)) SafeProxy_UnsetProp(ent,"m_nModelIndex",owner);
    }
    legsModel[owner]=0;
    legsRef[owner]=0;
}

void BindBody(int owner, int ent, int next) {
    int current;
    if (legsModel[owner]) {
        if (legsModel[owner]==next && SafeProxy_GetProp(ent,"m_nModelIndex",current,owner) && current==next) return;
        ReleaseBody(owner);
    }
    if (SafeProxy_HasProp(ent,"m_nModelIndex",owner) || SafeProxy_HasProp(ent,"m_nModelIndex")) return;
    SafeProxy_SetProp(ent,"m_nModelIndex",next,owner);
    legsRef[owner]=EntIndexToEntRef(ent);
    legsModel[owner]=next;
    legsApplied++;
}

int BodyModel(int owner) {
    if (!opted[owner] || !chosen[owner] || !IsClientInGame(owner) || IsFakeClient(owner) ||
        GetClientTeam(owner)!=2 || !IsPlayerAlive(owner)) return 0;
    int slot=ActorSlot(owner);
    if (slot<0) return 0;
    int next=rigModel[chosen[owner]][slot];
    return next ? next : models[chosen[owner]];
}

void SyncBodies(bool discover) {
    if (!tracking) return;
    int wanted[MAXPLAYERS+1], missing;
    for (int i=1; i<=MaxClients; i++) {
        int next=BodyModel(i);
        if (legsModel[i]) {
            int ent=EntRefToEntIndex(legsRef[i]);
            if (next && BodyOwner(ent)==i) {
                BindBody(i,ent,next);
                continue;
            }
            ReleaseBody(i);
        }
        if (next) {
            wanted[i]=next;
            missing++;
        }
    }
    if (!discover || !missing) return;
    int ent=-1;
    while ((ent=FindEntityByClassname(ent,"prop_dynamic*"))!=-1) {
        int owner=BodyOwner(ent);
        if (!owner || !wanted[owner]) continue;
        BindBody(owner,ent,wanted[owner]);
        wanted[owner]=0;
        if (--missing==0) break;
    }
}

void MirrorIdle(int bot, int owner) {
    if (bot<1 || bot>MaxClients || !IsClientInGame(bot) || !IsFakeClient(bot)) return;
    int role, serial;
    if (owner>0 && owner<=MaxClients && IsClientInGame(owner) && !IsFakeClient(owner)
        && opted[owner] && chosen[owner] && GetClientTeam(owner)!=3) {
        role=chosen[owner];
        serial=GetClientSerial(owner);
    }
    idleMiss[bot]=0;
    if (idleSerial[bot]==serial && chosen[bot]==role) return;
    idleSerial[bot]=serial;
    chosen[bot]=role;
    opted[bot]=(role!=0);
    if (role) idleTransfers++;
    UpdateActor(bot);
}

void ReleaseIdle(int owner) {
    for (int i=1; i<=MaxClients; i++) {
        if (idleSerial[i] && GetClientFromSerial(idleSerial[i])==owner) MirrorIdle(i,0);
    }
}

public void Replaced(Event event,const char[] name,bool dontBroadcast) {
    int user=event.GetInt("player"), botid=event.GetInt("bot");
    int player=GetClientOfUserId(user), bot=GetClientOfUserId(botid);
    if (StrEqual(name,"player_bot_replace")) {
        MirrorIdle(bot,player);
    } else {
        MirrorIdle(bot,0);
        if (player && IsClientInGame(player)) ReleaseIdle(player);
    }
    ScheduleRefresh(user);
    ScheduleRefresh(botid);
}

public Action MaintainView(Handle timer) {
    if (!tracking) return Plugin_Stop;
    for (int i=1; i<=MaxClients; i++) {
        if (!preferenceReady[i] && IsClientInGame(i) && !IsFakeClient(i)) RestorePreference(i);
    }
    for (int i=1; i<=MaxClients; i++) {
        if (!IsClientInGame(i) || !IsFakeClient(i) || GetClientTeam(i)!=2) continue;
        if (HasEntProp(i,Prop_Send,"m_humanSpectatorUserID")) {
            int owner=GetClientOfUserId(GetEntProp(i,Prop_Send,"m_humanSpectatorUserID"));
            if (owner && IsClientInGame(owner) && GetClientTeam(owner)==1) MirrorIdle(i,owner);
            else if (idleSerial[i] && ++idleMiss[i]>=3) MirrorIdle(i,0);
        } else if (idleSerial[i]) {
            int owner=GetClientFromSerial(idleSerial[i]);
            if (!owner || !IsClientInGame(owner) || GetClientTeam(owner)!=1 || !opted[owner]) MirrorIdle(i,0);
        }
    }
    // Repair an evicted layer without re-sending hands, sound or chat.
    for (int actor=1; actor<=MaxClients; actor++) {
        if (!chosen[actor] || !IsClientInGame(actor)) continue;
        int slot=rigCount ? ActorSlot(actor) : -1;
        for (int viewer=1; viewer<=MaxClients; viewer++) {
            if (opted[viewer] && IsClientInGame(viewer) && !IsFakeClient(viewer)) UpdatePair(actor,viewer,slot);
        }
    }
    static int ticks;
    SyncBodies(++ticks%3==1);
    RefreshCorpses(0);
    return Plugin_Continue;
}

void ScheduleRefresh(int userid) {
    int client=GetClientOfUserId(userid);
    if (!client || !IsClientInGame(client)) return;
    RequestFrame(Reapply,userid);
    CreateTimer(0.35,DelayedRefresh,GetClientSerial(client),TIMER_FLAG_NO_MAPCHANGE);
}

public Action DelayedRefresh(Handle timer,int serial) {
    int actor=GetClientFromSerial(serial);
    if (actor && IsClientInGame(actor) && chosen[actor]) Reapply(GetClientUserId(actor));
    return Plugin_Stop;
}

public void BodyState(Event event,const char[] name,bool dontBroadcast) {
    ScheduleRefresh(event.GetInt(StrEqual(name,"revive_success") ? "subject" : "userid"));
}

// Preferences live in this server process only. No client slot, nickname or
// model index survives as a player identity. Never cache bots or pending IDs.
bool AccountKey(int client, char[] key, int size) {
    if (!IsClientInGame(client) || IsFakeClient(client) || !IsClientAuthorized(client)) return false;
    int account=GetSteamAccountID(client,true);
    if (!account) return false;
    IntToString(account,key,size);
    return true;
}

void SavePreference(int client) {
    edited[client]=true;
    char key[16];
    if (!tracking || !AccountKey(client,key,sizeof(key))) return;
    int value=(opted[client] ? 64+chosen[client] : 0)
        | (muteVoice[client] ? 128 : 0) | (handsDisabled[client] ? 256 : 0);
    if (value) preferences.SetValue(key,value);
    else preferences.Remove(key);
    preferenceReady[client]=true;
}

void RestorePreference(int client) {
    if (!tracking || preferenceReady[client]) return;
    char key[16];
    if (!AccountKey(client,key,sizeof(key))) return;
    // An explicit command during authentication wins over an older setting.
    if (edited[client]) {
        SavePreference(client);
        return;
    }
    preferenceReady[client]=true;
    int value;
    if (!preferences.GetValue(key,value)) return;
    int n=value & 63;
    if (n>32 || (n && !models[n])) return;
    muteVoice[client]=(value & 128)!=0;
    handsDisabled[client]=(value & 256)!=0;
    if (!(value & 64)) return;
    opted[client]=true;
    chosen[client]=n;
    restored++;
    for (int i=1; i<=MaxClients; i++) UpdatePair(i,client);
    HandSignal(client);
    if (n) ScheduleRefresh(GetClientUserId(client));
}

public void OnClientPostAdminCheck(int client) {
    RestorePreference(client);
}

void StartView() {
    preferences=new StringMap();
    RegConsoleCmd("sm_bpvoice", VoiceSettings, "BP voice on/off for this listener");
    RegConsoleCmd("sm_bprefresh", RefreshSettings, "Refresh the BP models you see");
    RegConsoleCmd("sm_bpstatus", DisplayStatus, "Your BP view and voice settings");
    RegConsoleCmd("sm_bpsync", Sync, "Choose original or BP models on this client");
    RegConsoleCmd("sm_bp", SelectBP, "Select your BP model");
    RegConsoleCmd("sm_bpstudio", SelectBP, "Open BP roster (alternate command)");
    RegServerCmd("bp_show", ShowForUser, "Open the BP menu for one connected userid");
    RegConsoleCmd("sm_bphands", HandSettings, "BP hands status or on/off");
    rollSpeed = FindConVar("sv_rollspeed");
    rollAngle = FindConVar("sv_rollangle");
    if (rollSpeed != null) rollSpeed.AddChangeHook(RollChanged);
    if (rollAngle != null) rollAngle.AddChangeHook(RollChanged);
    AddNormalSoundHook(ViewSound);
    HookEvent("player_team", TeamChanged);
    HookEvent("player_spawn", Spawned);
    HookEvent("player_bot_replace", Replaced);
    HookEvent("bot_player_replace", Replaced);
    HookEventEx("player_incapacitated", BodyState);
    HookEventEx("player_ledge_grab", BodyState);
    HookEventEx("revive_success", BodyState);
    HookEventEx("player_death", RememberDeath, EventHookMode_Pre);
    HookEventEx("player_death", BodyState);
}

// A server console can offer the menu without forcing anyone to opt in.
public Action ShowForUser(int args) {
    char arg[16];
    int uid;
    if (args == 1) GetCmdArg(1, arg, sizeof(arg));
    if (!arg[0] || StringToIntEx(arg, uid) != strlen(arg) || uid <= 0) {
        PrintToServer("[BP View] Usage: bp_show <userid> (see status)");
        return Plugin_Handled;
    }
    int client = GetClientOfUserId(uid);
    if (!client || !IsClientInGame(client) || IsFakeClient(client)) {
        PrintToServer("[BP View] No active player with userid %d", uid);
        return Plugin_Handled;
    }
    ShowList(client, 1);
    PrintToServer("[BP View] Sent BP roster to userid %d", uid);
    return Plugin_Handled;
}

void ReportCommands() {
    char map[128];
    GetCurrentMap(map, sizeof(map));
    int humans;
    for (int i = 1; i <= MaxClients; i++)
        if (IsClientInGame(i) && !IsFakeClient(i)) humans++;
    int bodies, idle;
    for (int i=1; i<=MaxClients; i++) {
        if (legsModel[i]) bodies++;
        if (idleSerial[i]) idle++;
    }
    PrintToServer("[BP View] legs=%d binds=%d idle=%d transfers=%d refresh=%d",bodies,legsApplied,idle,idleTransfers,stateRepairs);
    PrintToServer("[BP View] rigs=%d portraits=%d filtered=%d restored=%d",rigCount,panelCount,voiceDrops,restored);
    PrintToServer("[BP Audio] bp_events=%d muted_recipients=%d gun_events=%d",voiceEvents,voiceMuted,gunEvents);
    PrintToServer("[BP Hands] slots=%d channel=%s", handCount, CanSignal() ? "ready" : "unavailable");
    PrintToServer("[BP View] 1.0.1 map=%s humans=%d sm_bp=%d sm_bpsync=%d", map, humans,
        CommandExists("sm_bp"), CommandExists("sm_bpsync"));
    PrintToServer("[BP View] say=%d clientcmd=%d command=%d fallback=%d lists=%d",
        chatSeen, clientCommands, directCalls, fallbackCalls, listCalls);
}

void LoadView() {
    chatSeen = clientCommands = directCalls = fallbackCalls = listCalls = 0;
    roleCount = 0;
    for (int n = 1; n <= 32; n++) {
        models[n] = 0;
        assetName[n][0]=0;
    }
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
        strcopy(assetName[n], sizeof(assetName[]), cols[1]);
        roleCount++;
    }
    delete list;
    if (!roleCount) SetFailState("Empty BP roster");
    LoadHands();
    LoadRigs();
    // Content-addressed model names, in slot order, not map-local indices.
    char signature[sizeof(rosterKey)];
    for (int n=1; n<=32; n++) {
        StrCat(signature,sizeof(signature),assetName[n]);
        StrCat(signature,sizeof(signature),"|");
    }
    if (!StrEqual(signature,rosterKey)) {
        preferences.Clear();
        strcopy(rosterKey,sizeof(rosterKey),signature);
    }
    StartTracking();
    for (int i=1;i<=MaxClients;i++) RestorePreference(i);
}

int ActorSlot(int actor) {
    char path[PLATFORM_MAX_PATH], expected[96];
    GetClientModel(actor, path, sizeof(path));
    for (int j; j<8; j++) {
        Format(expected,sizeof(expected),"models/survivors/survivor_%s.mdl",survivorSlots[j]);
        if (StrEqual(path,expected,false)) return j;
    }
    return -1;
}

void LoadRigs() {
    rigCount = voiceDrops = restored = voiceEvents = voiceMuted = gunEvents = 0;
    for (int n=1; n<=32; n++)
        for (int j; j<8; j++) rigModel[n][j]=0;
    char path[PLATFORM_MAX_PATH], line[160], field[4][32];
    BuildPath(Path_SM,path,sizeof(path),"configs/bp_rigs.txt");
    File list=OpenFile(path,"r");
    if (list==null) return;
    while (list.ReadLine(line,sizeof(line))) {
        TrimString(line);
        if (ExplodeString(line,"\t",field,4,sizeof(field[]))!=4) continue;
        int n=StringToInt(field[0]), j=StringToInt(field[2]);
        if (n<1 || n>32 || j<0 || j>=8 || !models[n] || !StrEqual(assetName[n],field[1])) continue;
        Format(path,sizeof(path),"models/survivors/%s.mdl",field[3]);
        if (!IsAsset(path) || !FileExists(path,true) || rigModel[n][j]) continue;
        rigModel[n][j]=PrecacheModel(path,true);
        if (rigModel[n][j]>0) rigCount++;
    }
    delete list;
}

void LoadHands() {
    handCount = panelCount = 0;
    for (int n=1; n<=32; n++) panelIndex[n]=0;
    for (int n = 1; n <= 32; n++) handSlot[n] = false;
    char file[PLATFORM_MAX_PATH], line[128], fields[3][32];
    BuildPath(Path_SM, file, sizeof(file), "configs/bp_hands.txt");
    File list = OpenFile(file, "r");
    if (list == null) return;
    while (list.ReadLine(line, sizeof(line))) {
        TrimString(line);
        if (!line[0]) continue;
        int n;
        int columns = ExplodeString(line, "\t", fields, 3, sizeof(fields[]));
        if (columns < 2 ||
            StringToIntEx(fields[0], n) != strlen(fields[0]) || n < 1 || n > 32 ||
            !models[n] || handSlot[n] || panelIndex[n] || !StrEqual(fields[1], assetName[n])) {
            LogError("Skipping unknown or outdated BP hands entry in configs/bp_hands.txt");
            continue;
        }
        handSlot[n] = true;
        handCount++;
        if (columns==3) {
            int frame=StringToInt(fields[2]);
            if (frame<0 && frame>=-4) {
                handSlot[n]=false;
                handCount--;
                frame=-frame;
            }
            if (frame>0 && frame<=4) {
                panelIndex[n]=frame;
                panelCount++;
            }
        }
    }
    delete list;
}

bool CanSignal() {
    return rollSpeed != null && rollAngle != null && (rollSpeed.Flags & FCVAR_REPLICATED) != 0
        && rollAngle.FloatValue == 0.0 && rollSpeed.FloatValue == 200.0;
}

void RestoreHands(int client) {
    if (!signalled[client]) return;
    signalled[client] = false;
    if (IsClientInGame(client) && !IsFakeClient(client)) {
        char value[32];
        rollSpeed.GetString(value, sizeof(value));
        SendConVarValue(client, rollSpeed, value);
    }
}

void HandSignal(int client) {
    int n = chosen[client];
    if (!opted[client] || !CanSignal() || !IsClientInGame(client) || IsFakeClient(client)) {
        RestoreHands(client);
        return;
    }
    bool show = handSlot[n] && !handsDisabled[client] && GetClientTeam(client)==2;
    int code=show ? 200+n : 0;
    if (panelCount) {
        // Eight base-five HUD digits plus an independent local sleeve selector.
        // Stay below 2^22 for exact float transport including half-unit bias.
        int frames[8], packed;
        for (int i=1; i<=MaxClients; i++) {
            if (!chosen[i] || !opted[i] || !IsClientInGame(i) || GetClientTeam(i)!=2) continue;
            int j=ActorSlot(i);
            if (j>=0 && (!frames[j] || i==client)) frames[j]=panelIndex[chosen[i]];
        }
        for (int j=7; j>=0; j--) packed=packed*5+frames[j];
        code=packed*8+(show ? panelIndex[n] : 0);
        if (code) code+=512;
    }
    if (!code) {
        RestoreHands(client);
        return;
    }
    char value[16];
    IntToString(code, value, sizeof(value));
    if (SendConVarValue(client, rollSpeed, value)) signalled[client] = true;
    else {
        RestoreHands(client);
        PrintToChat(client, "[BP] 手臂信号发送失败，第三人称和语音仍可用。");
    }
}

public void RollChanged(ConVar convar, const char[] oldValue, const char[] newValue) {
    for (int i=1; i<=MaxClients; i++) if (opted[i] || signalled[i]) HandSignal(i);
}

public void OnMapEnd() {
    tracking=false;
    for (int i=1; i<=MaxClients; i++) {
        ClearCorpse(i);
        deathModel[i]=0;
        ReleaseBody(i);
        RestoreHands(i);
    }
}

public void OnPluginEnd() {
    OnMapEnd();
}

public Action HandSettings(int client, int args) {
    if (!client || !IsClientInGame(client)) return Plugin_Handled;
    pending[client] = NoRequest;
    directCalls++;
    char arg[12];
    if (args) GetCmdArg(1, arg, sizeof(arg));
    ShowHands(client, arg);
    return Plugin_Handled;
}

void ShowHands(int client, const char[] arg) {
    if (StrEqual(arg, "off", false)) handsDisabled[client] = true;
    else if (StrEqual(arg, "on", false)) handsDisabled[client] = false;
    if (StrEqual(arg,"off",false) || StrEqual(arg,"on",false)) SavePreference(client);
    HandSignal(client);
    if (!handSlot[chosen[client]] && panelIndex[chosen[client]]) {
        PrintToChat(client, "[BP] 全员共用裸手，开关不改变固定手模。");
        return;
    }
    PrintToChat(client, "[BP] 编号 %d | 手臂 %s | 1.0.1", chosen[client],
        signalled[client] && handSlot[chosen[client]] && !handsDisabled[client] ? "已发切换信号" : "原版");
}

void ResetSlot(int i) {
    deathModel[i]=0;
    for (int row=1; row<=MaxClients; row++) corpseSent[row][i]=false;
    legsRef[i]=legsModel[i]=idleSerial[i]=idleMiss[i]=0;
    muteVoice[i]=preferenceReady[i]=edited[i]=false;
    refreshUntil[i]=refreshAgain[i]=0.0;
    signalled[i] = false;
    handsDisabled[i] = false;
    pending[i] = NoRequest;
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
    RestorePreference(client);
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
void UpdatePair(int actor, int viewer, int knownSlot=-2) {
    if (!IsClientInGame(viewer) || IsFakeClient(viewer) || !IsClientInGame(actor)) return;
    int next = (opted[viewer] && opted[actor] && GetClientTeam(actor) == 2) ? models[chosen[actor]] : 0;
    // Do not swap the local survivor on jump. A viewer may request a
    // short stock interval to let the client rebuild stale weapon bindings.
    if (refreshUntil[viewer]>GetGameTime()) next=0;
    if (next && rigCount) {
        int j=knownSlot==-2 ? ActorSlot(actor) : knownSlot;
        // During spawn the original slot may not yet be available. Never
        // attach a different survivor's default animation rig in that interval.
        if (j<0) next=0;
        else if (rigModel[chosen[actor]][j]>0) next=rigModel[chosen[actor]][j];
    }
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
    if (panelCount) {
        for (int i=1; i<=MaxClients; i++) if (opted[i] || signalled[i]) HandSignal(i);
    } else HandSignal(actor);
    for (int i = 1; i <= MaxClients; i++) UpdatePair(actor, i);
    SyncBodies(false);
    // Only engine-assigned entities and validated numeric roster slots reach VScript.
    char signal[144];
    Format(signal, sizeof(signal), "if (\"BPStudioAudioRC17\" in getroottable()) ::BPStudioAudioRC17.viewRole(self,%d)", GetClientTeam(actor)==2 ? chosen[actor] : 0);
    SetVariantString(signal);
    AcceptEntityInput(actor, "RunScriptCode");
}

public void OnClientDisconnect(int client) {
    ReleaseBody(client);
    ReleaseIdle(client);
    if (chosen[client] && IsClientInGame(client)) {
        chosen[client] = 0;
        UpdateActor(client);
    }
    ResetSlot(client);
}

public void TeamChanged(Event event, const char[] name, bool dontBroadcast) {
    int client = GetClientOfUserId(event.GetInt("userid"));
    if (!client || !IsClientInGame(client)) return;
    int team=event.GetInt("team");
    if (team==2 && !IsFakeClient(client)) ReleaseIdle(client);
    if (team==3 || (IsFakeClient(client) && team!=2)) {
        ReleaseIdle(client);
        if (IsFakeClient(client)) MirrorIdle(client,0);
        // A temporary team transition is not a user opt-out. The model and
        // voice projection are gated to survivors, even with a saved choice.
        if (IsFakeClient(client) && chosen[client]) {
            chosen[client]=0;
            UpdateActor(client);
        }
    }
    // Team 1 is also used for idle. Keep the human's preference while spectating.
    ScheduleRefresh(event.GetInt("userid"));
}

public void Spawned(Event event, const char[] name, bool dontBroadcast) {
    ScheduleRefresh(event.GetInt("userid"));
}

public void Reapply(any uid) {
    int actor = GetClientOfUserId(uid);
    if (actor && IsClientInGame(actor) && chosen[actor]) {
        // UpdatePair already repairs missing overrides. Preserve matching
        // layers instead of removing and recreating them twice on each spawn.
        UpdateActor(actor);
        SyncBodies(true);
        stateRepairs++;
    }
}

public Action ViewSound(int clients[MAXPLAYERS], int &count, char sample[PLATFORM_MAX_PATH],
    int &entity, int &channel, float &volume, int &level, int &pitch, int &flags,
    char entry[PLATFORM_MAX_PATH], int &seed) {
    bool bp = StrContains(sample,"bpstudio/fastdl/",false)>=0 ||
              StrContains(entry,"bpstudio/fastdl/",false)>=0 ||
              StrContains(sample,"bpstudio\\fastdl\\",false)>=0 ||
              StrContains(entry,"bpstudio\\fastdl\\",false)>=0;
    if (bp) voiceEvents++;
    if (!bp) {
        // Observe weapon events without modifying any recipient or parameter.
        if (StrContains(sample,"gunfire/",false)>=0 || StrContains(sample,"gunfire\\",false)>=0) {
            gunEvents++;
            return Plugin_Continue;
        }
        if (entity<1 || entity>MaxClients || !chosen[entity] || !opted[entity]
            || !IsClientInGame(entity) || GetClientTeam(entity)!=2) return Plugin_Continue;
        bool speech=StrContains(sample,"player/survivor/voice/",false)>=0 ||
                    StrContains(sample,"player\\survivor\\voice\\",false)>=0 ||
                    StrContains(entry,"player/survivor/voice/",false)>=0 ||
                    StrContains(entry,"player\\survivor\\voice\\",false)>=0 ||
                    StrContains(entry,"Player.SurvivorVoice",false)==0;
        if (!speech) return Plugin_Continue;
    }
    int n = 0;
    for (int i = 0; i < count; i++) {
        int c = clients[i];
        bool listens=c>0 && c<=MaxClients && opted[c] && !muteVoice[c];
        if (listens==bp) clients[n++] = c;
        else if (bp) voiceMuted++;
        else voiceDrops++;
    }
    if (!n) return Plugin_Stop;
    if (n == count) return Plugin_Continue;
    count = n;
    return Plugin_Changed;
}

public int RosterMenu(Menu menu, MenuAction action, int client, int item) {
    if (action == MenuAction_End) delete menu;
    else if (action == MenuAction_Select && IsClientInGame(client)) {
        char value[12];
        if (menu.GetItem(item, value, sizeof(value))) {
            if (StrEqual(value, "sync")) ShowSync(client, "");
            else HandleRole(client, value);
        }
    }
    return 0;
}

void ShowList(int client, int page) {
    listCalls++;
    int total = (roleCount + 4) / 5;
    if (page < 1 || page > total) page = 1;
    PrintToChat(client, "[BP] !bp 0 恢复角色 | !bpsync 显示偏好 | %d/%d", page, total);
    PrintToConsole(client, "[BP] %d/%d  sm_bp <number> | sm_bpsync on/off", page, total);
    Menu menu = new Menu(RosterMenu);
    menu.SetTitle("BP 选角 %d/%d · %s", page, total, opted[client] ? "已开启" : "原版");
    if (!opted[client]) menu.AddItem("sync", "已装资源？打开 BP 显示设置");
    int idx = 0;
    char value[12], label[128];
    for (int n = 1; n <= 32; n++) {
        if (!models[n]) continue;
        if (idx / 5 == page - 1) {
            PrintToChat(client, "[BP] !bp %d   %s", n, names[n]);
            PrintToConsole(client, "[BP] sm_bp %d   %s", n, names[n]);
            IntToString(n, value, sizeof(value));
            Format(label, sizeof(label), "%02d  %s", n, names[n]);
            menu.AddItem(value, label, opted[client] ? ITEMDRAW_DEFAULT : ITEMDRAW_DISABLED);
        }
        idx++;
    }
    if (opted[client]) menu.AddItem("0", "恢复自己的原模型");
    if (page < total) PrintToChat(client, "[BP] 下一页 !bp +%d", page+1);
    if (total > 1) {
        Format(value, sizeof(value), "+%d", page < total ? page + 1 : 1);
        menu.AddItem(value, page < total ? "下一页" : "返回首页");
    }
    if (GetClientMenu(client) != MenuSource_None) {
        delete menu;
        return;
    }
    if (!menu.Display(client, 25)) delete menu;
}

void ChooseView(int client, bool enabled) {
    opted[client] = enabled;
    RefreshCorpses(0);
    if (!enabled) ReleaseIdle(client);
    if (!enabled && chosen[client]) {
        chosen[client] = 0;
        UpdateActor(client);
    }
    for (int i = 1; i <= MaxClients; i++) UpdatePair(i, client);
    if (panelCount) HandSignal(client);
    SavePreference(client);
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

// Parse only BP's public commands. Never pass chat text to the console.
BPRequest ParseChat(const char[] text, char[] arg, int size) {
    char line[160], verb[24];
    if (strlen(text) >= sizeof(line)) return NoRequest;
    strcopy(line, sizeof(line), text);
    TrimString(line);
    int start = BreakString(line, verb, sizeof(verb));
    BPRequest kind;
    if (StrEqual(verb, "!bp", false) || StrEqual(verb, "/bp", false) || StrEqual(verb, "！bp", false))
        kind = RosterRequest;
    else if (StrEqual(verb, "!bpsync", false) || StrEqual(verb, "/bpsync", false) || StrEqual(verb, "！bpsync", false))
        kind = SyncRequest;
    else if (StrEqual(verb, "!bphands", false) || StrEqual(verb, "/bphands", false) || StrEqual(verb, "！bphands", false))
        kind = HandsRequest;
    else if (StrEqual(verb,"!bpvoice",false) || StrEqual(verb,"/bpvoice",false) || StrEqual(verb,"！bpvoice",false)) kind=VoiceRequest;
    else if (StrEqual(verb,"!bprefresh",false) || StrEqual(verb,"/bprefresh",false) || StrEqual(verb,"！bprefresh",false)) kind=RefreshRequest;
    else if (StrEqual(verb,"!bpstatus",false) || StrEqual(verb,"/bpstatus",false) || StrEqual(verb,"！bpstatus",false)) kind=StatusRequest;
    else return NoRequest;
    arg[0] = 0;
    if (start >= 0) {
        if (strlen(line[start]) >= size) return NoRequest;
        strcopy(arg, size, line[start]);
        TrimString(arg);
        StripQuotes(arg);
    }
    return kind;
}

public Action OnClientSayCommand(int client, const char[] command, const char[] text) {
    if (!client || !IsClientInGame(client) || IsFakeClient(client)) return Plugin_Continue;
    char arg[128];
    BPRequest kind = ParseChat(text, arg, sizeof(arg));
    if (kind == NoRequest) return Plugin_Continue;
    chatSeen++;
    QueueRequest(client, kind, arg);
    return Plugin_Continue;
}

void ReadArgument(int args, char[] arg, int size) {
    arg[0] = 0;
    if (!args) return;
    GetCmdArgString(arg, size);
    StripQuotes(arg);
    TrimString(arg);
}

// Also handle the exact BP console commands if a server loses their command
// hooks. Normal callbacks cancel this request before the next frame.
public Action OnClientCommand(int client, int args) {
    char cmd[32];
    GetCmdArg(0, cmd, sizeof(cmd));
    BPRequest kind;
    if (StrEqual(cmd, "sm_bp", false) || StrEqual(cmd, "sm_bpstudio", false)) kind = RosterRequest;
    else if (StrEqual(cmd, "sm_bpsync", false)) kind = SyncRequest;
    else if (StrEqual(cmd, "sm_bphands", false)) kind = HandsRequest;
    else if (StrEqual(cmd,"sm_bpvoice",false)) kind=VoiceRequest;
    else if (StrEqual(cmd,"sm_bprefresh",false)) kind=RefreshRequest;
    else if (StrEqual(cmd,"sm_bpstatus",false)) kind=StatusRequest;
    else return Plugin_Continue;
    if (!client || !IsClientInGame(client) || IsFakeClient(client)) return Plugin_Continue;
    char arg[128];
    ReadArgument(args, arg, sizeof(arg));
    clientCommands++;
    QueueRequest(client, kind, arg);
    return Plugin_Handled;
}

void QueueRequest(int client, BPRequest kind, const char[] arg) {
    if (pending[client] == NoRequest) RequestFrame(CheckChat, GetClientSerial(client));
    pending[client] = kind;
    strcopy(pendingArg[client], sizeof(pendingArg[]), arg);
}

public void CheckChat(any serial) {
    int client = GetClientFromSerial(serial);
    if (!client || !IsClientInGame(client) || pending[client] == NoRequest) return;
    BPRequest kind = pending[client];
    pending[client] = NoRequest;
    fallbackCalls++;
    if (kind == SyncRequest) ShowSync(client, pendingArg[client]);
    else if (kind == HandsRequest) ShowHands(client, pendingArg[client]);
    else if (kind==VoiceRequest) SetVoice(client,pendingArg[client]);
    else if (kind==RefreshRequest) RefreshSettings(client,0);
    else if (kind==StatusRequest) DisplayStatus(client,0);
    else HandleRole(client, pendingArg[client]);
}

public Action DisplayStatus(int client, int args) {
    if (!client || !IsClientInGame(client)) return Plugin_Handled;
    pending[client]=NoRequest;
    PrintToChat(client,"[BP] 1.0.1 | 显示 %s | 编号 %d | 语音 %s | 换图记忆 %s",
        opted[client] ? "开" : "关",chosen[client],
        opted[client] && !muteVoice[client] ? "BP" : "原版",preferenceReady[client] ? "就绪" : "等待验证");
    return Plugin_Handled;
}

void SetVoice(int client,const char[] arg) {
    bool off=StrEqual(arg,"off",false);
    if (off || StrEqual(arg,"on",false)) {
        muteVoice[client]=off;
        SavePreference(client);
    }
    DisplayStatus(client,0);
    PrintToChat(client,"[BP] !bpvoice off 听原声，!bpvoice on 听 BP。只影响自己，保留选角。");
}

public Action VoiceSettings(int client,int args) {
    if (!client || !IsClientInGame(client)) return Plugin_Handled;
    char arg[16];
    ReadArgument(args,arg,sizeof(arg));
    SetVoice(client,arg);
    return Plugin_Handled;
}

public Action RefreshSettings(int client,int args) {
    if (!client || !IsClientInGame(client)) return Plugin_Handled;
    pending[client]=NoRequest;
    if (!opted[client]) return DisplayStatus(client,0);
    float now=GetGameTime();
    if (now<refreshAgain[client]) return Plugin_Handled;
    refreshUntil[client]=now+0.25;
    refreshAgain[client]=now+3.0;
    for (int actor=1;actor<=MaxClients;actor++) UpdatePair(actor,client);
    CreateTimer(0.30,EndRefresh,GetClientSerial(client),TIMER_FLAG_NO_MAPCHANGE);
    PrintToChat(client,"[BP] 正在刷新你看到的模型，选角和语音保持不变。");
    return Plugin_Handled;
}

public Action EndRefresh(Handle timer,int serial) {
    int client=GetClientFromSerial(serial);
    if (client && IsClientInGame(client)) {
        refreshUntil[client]=0.0;
        for (int actor=1;actor<=MaxClients;actor++) UpdatePair(actor,client);
    }
    return Plugin_Stop;
}

public Action Sync(int client, int args) {
    if (!client || !IsClientInGame(client)) return Plugin_Handled;
    pending[client] = NoRequest;
    directCalls++;
    char arg[16];
    if (args) GetCmdArg(1, arg, sizeof(arg));
    ShowSync(client, arg);
    return Plugin_Handled;
}

void ShowSync(int client, const char[] arg) {
    if (StrEqual(arg,"off",false)) ChooseView(client, false);
    else if (StrEqual(arg,"on",false)) ChooseView(client, true);
    else {
        Menu menu = new Menu(ViewMenu);
        menu.SetTitle("BP 角色同步 · 当前%s", opted[client] ? "已开启" : "原版");
        menu.AddItem("off", "使用原版外观和声音");
        menu.AddItem("on", syncClient ? "已同步或装好本服离线包，开启 BP" : (preload ? "已下载，开启 BP" : "已装本服资源包，开启 BP"));
        menu.AddItem("web", syncClient ? "如何使用 BP Sync" : "查看资源网址和说明");
        if (!menu.Display(client, 25)) {
            delete menu;
            PrintToChat(client, "[BP] 已安装资源可发 !bpsync on，关闭发 !bpsync off。");
        }
    }
}

public Action SelectBP(int client, int args) {
    if (!client || !IsClientInGame(client)) return Plugin_Handled;
    pending[client] = NoRequest;
    directCalls++;
    char arg[128];
    ReadArgument(args, arg, sizeof(arg));
    HandleRole(client, arg);
    return Plugin_Handled;
}

void HandleRole(int client, const char[] arg) {
    if (!arg[0] || arg[0]=='+') {
        ShowList(client, arg[0]=='+' ? StringToInt(arg[1]) : 1);
        return;
    }
    if (!opted[client]) { ShowSync(client, ""); return; }
    if (!StrEqual(arg,"0") && (GetClientTeam(client)!=2 || !IsPlayerAlive(client))) {
        PrintToChat(client, "[BP] 请在幸存者存活时选角。");
        return;
    }
    int n;
    if (StringToIntEx(arg,n) != strlen(arg)) {
        n = -1;
        for (int i = 1; i <= 32; i++) {
            if (!models[i] || !StrEqual(arg,names[i])) continue;
            if (n != -1) {
                PrintToChat(client, "[BP] 重名角色请用编号。");
                return;
            }
            n = i;
        }
    }
    if (n < 0 || n > 32 || (n && !models[n])) {
        PrintToChat(client, "[BP] 未找到，输入 !bp 查看。");
        return;
    }
    if (!n) ReleaseIdle(client);
    chosen[client] = n;
    SavePreference(client);
    UpdateActor(client);
    if (n) SyncBodies(true);
    if (n) PrintToChat(client, "[BP] 已选择 %s", names[n]);
    else PrintToChat(client, "[BP] 已恢复原模型。");
}
