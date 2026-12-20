// Mixed room: SourceMod owns all chat and viewer-specific model overrides.
// Keep the server's actual actors unchanged. Only select an action voice bank.
bp.viewModels <- {}
bp.stockModelKey <- bp.modelKey
bp.modelKey = function(actor) {
    if (actor in viewModels) return viewModels[actor]
    return stockModelKey(actor)
}
bp.viewRole <- function(actor,n) {
    if (actor==null || !actor.IsValid()) return
    // Incap/revive and spawn refresh the same projection multiple times.
    // An unchanged voice bank must retain cooldowns and pending replies.
    if (n in roster && actor in viewModels && viewModels[actor]==roster[n].path) return
    if (!(n in roster) && !(actor in viewModels)) return
    if (actor in jaws) stopJaw(actor)
    if (n in roster) viewModels[actor] <- roster[n].path
    else if (actor in viewModels) delete viewModels[actor]
    foreach (states in [actors,pendingThanks,replies]) {
        if (actor in states) delete states[actor]
    }
}
bp.modelTick <- function() {
    local stale=[]
    foreach (p,path in viewModels) if (!p.IsValid()) stale.append(p)
    local finished=[]
    foreach (p,until in playing) if (!p.IsValid() || Time()>=until) finished.append(p)
    foreach (p in finished) delete playing[p]
    foreach (p in stale) {
        if (p in jaws) delete jaws[p]
        delete viewModels[p]
    }
}
// Only drive a verified BP jaw while its own voice plays. Keep the original
// voice emission independent of animation and never replace an actor think.
bp.jaws <- {}
bp.stopJaw <- function(p) {
    if (!(p in jaws)) return
    local a=jaws[p]
    delete jaws[p]
    if (p==null || !p.IsValid()) return
    local current=NetProps.GetPropFloatArray(p,"m_flexWeight",a.index)
    if (fabs(current-a.last)<0.002)
        NetProps.SetPropFloatArray(p,"m_flexWeight",a.restWeight,a.index)
}
bp.stepJaw <- function(p) {
    if (!(p in jaws)) return
    local a=jaws[p]
    local i=((Time()-a.start)*15+0.3).tointeger()
    if (i<0 || i>=a.line.len() || !alive(p) || !(p in viewModels) ||
        viewModels[p]!=a.model || NetProps.GetPropInt(p,"m_survivorCharacter")!=a.slot) {
        stopJaw(p)
        return
    }
    local current=NetProps.GetPropFloatArray(p,"m_flexWeight",a.index)
    if (fabs(current-a.last)>0.002) {
        delete jaws[p]
        return
    }
    a.last=a.restWeight+(1.0-a.restWeight)*(a.line[i]-48)*0.10
    NetProps.SetPropFloatArray(p,"m_flexWeight",a.last,a.index)
    DoEntFire("!self","RunScriptCode","::BPStudioAudioRC17.stepJaw(self)",0.05,p,p)
}
// Keep this clock independent from actor state and jaw animation. Reject
// overlapping requests immediately instead of enqueuing late speech.
bp.playing <- {}
bp.voiceReady = function(p) {
    return !(p in playing) || Time()>=playing[p]
}
bp.emitVoice <- function(sound,p) {
    if (!voiceReady(p)) return
    local duration=(sound in voiceTimes) ? voiceTimes[sound]/44100.0 : 3.0
    playing[p] <- Time()+duration+0.06
    EmitSoundOn(sound,p)
    try {
        if (!("envelopes" in this) || !(sound in envelopes) || !alive(p) || !(p in viewModels)) return
        local model=viewModels[p]
        if (!(model in jawSlots)) return
        local slot=NetProps.GetPropInt(p,"m_survivorCharacter")
        if (slot<0 || slot>=8) return
        local index=jawSlots[model][slot]
        if (index<0 || !NetProps.HasProp(p,"m_flexWeight") ||
            NetProps.GetPropArraySize(p,"m_flexWeight")<=index) return
        local scheduled=p in jaws
        if (scheduled) stopJaw(p)
        local restWeight=NetProps.GetPropFloatArray(p,"m_flexWeight",index)
        if (fabs(restWeight)>0.02) return
        jaws[p] <- {line=envelopes[sound],index=index,slot=slot,model=model,
                    start=Time(),restWeight=restWeight,last=restWeight}
        if (!scheduled) stepJaw(p)
    } catch(err) {
        if (p in jaws) delete jaws[p]
        once("jawError","BP voice animation unavailable: "+err)
    }
}
