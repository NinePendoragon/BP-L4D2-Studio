// Precache before players connect. ScriptMode_Init clears early event listeners.
if (!("BPStudioAudioRC17" in getroottable()))
    IncludeScript("bpstudio/audio_rc17",getroottable())
