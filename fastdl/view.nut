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
    if (n in roster) viewModels[actor] <- roster[n].path
    else if (actor in viewModels) delete viewModels[actor]
    foreach (states in [actors,pendingThanks,replies]) {
        if (actor in states) delete states[actor]
    }
}
bp.modelTick <- function() {
    local stale=[]
    foreach (p,path in viewModels) if (!p.IsValid()) stale.append(p)
    foreach (p in stale) delete viewModels[p]
}
