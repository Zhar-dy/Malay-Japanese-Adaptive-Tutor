// Malay UI text in one place. The tutor's own replies come from the backend.

export const T = {
  appTitle: "Tutor Jepun Adaptif",

  // Status bar
  status: {
    ollama: "Ollama",
    index: "Indeks",
    classifier: "Pengelas",
    voicevox: "VOICEVOX",
    ok: "sedia",
    down: "tidak dapat dihubungi",
    missingModel: (names) => `model tiada: ${names}`,
    indexMissing: "indeks tidak dimuatkan",
    notInstalled: "belum dipasang",
    checkedAt: (time) => `Disemak ${time}`,
    healthFailed: "Pelayan tidak menjawab",
  },

  // Ask mode
  ask: {
    placeholder: "Contoh: Apakah fungsi partikel wa?",
    level: "Tahap",
    allLevels: "Semua",
    button: "Tanya",
    empty: "Tulis soalan dahulu.",
  },

  // Practice mode
  practice: {
    needMeaning: "Tulis maksud ayat dahulu.",
    needAttempt: "Tulis ayat Jepun anda dahulu.",
    // Same text as the backend's precheck.NEED_JAPANESE (no model call for a romaji sentence).
    needJapanese: "Sila tulis ayat dalam tulisan Jepun (hiragana, katakana atau kanji), bukan romaji. "
      + "/ Please write the sentence in Japanese script, not romaji.",
    you: "Anda",
    tutor: "Tutor",
    helpBubble: "Saya masih keliru.",
    solved: "Betul!",
    revealed: "Item selesai. Tekan Ayat baharu untuk mencuba ayat lain.",
    solvedEnd: "Syabas! Tekan Ayat baharu untuk mencuba ayat lain.",
    correct: "Betul",
    notYet: "Belum betul",
    judgedBy: {
      reference: "padanan jawapan rujukan",
      llm: "model AI",
      case: "ayat kes (diketahui salah)",
      rule: "semakan tetap (わ ditulis untuk partikel topik)",
      unparsed: "output model tidak dapat dibaca, dianggap salah",
    },
    notJudged: "Tidak dinilai: anda minta bantuan",
    judgedLine: (verdict, by) => `${verdict} · dinilai oleh ${by}`,
    llmSaidCorrect: "model AI sendiri berkata betul",
    focus: (f) => `fokus: ${f}`,
    // Across sentences (adapt.py): fading and the level suggestion.
    level: (l) => `Tahap: ${l}`,
    briefHint: "petunjuk ringkas: 2 ayat terakhir anda baik",
    suggestUp: (n, l) => `Bagus! ${n} ayat berturut-turut betul dengan paling banyak satu petunjuk. `
      + `Mahu cuba tahap ${l}?`,
    suggestDown: (n, l) => `${n} ayat terakhir memerlukan pembetulan penuh. Mahu kembali ke tahap ${l}?`,
    acceptLevel: (l) => `Ya, tukar ke ${l}`,
    keepLevel: (l) => `Kekal ${l}`,
    levelChanged: (l) => `Tahap ditukar ke ${l}. Sumber tatabahasa kini sehingga ${l}.`,
    levelKept: (l) => `Kekal di tahap ${l}.`,
  },

  // Sources, sentence card, guard
  sources: "Sumber:",
  drawerClose: "Tutup",
  noSource: (ref) => `Sumber ${ref} tiada dalam jawapan ini.`,
  card: {
    title: "Ayat yang betul",
    romaji: "auto",
    meaning: "Maksud",
  },
  guard: {
    passed: "Semakan bocor jawapan: lulus",
    regenerated: "Semakan bocor jawapan: dikesan, petunjuk dijana semula",
    replaced: "Semakan bocor jawapan: dikesan, diganti dengan petunjuk neutral",
  },
  truncated: "Jawapan model terpotong.",

  // Audio (Phase 3B)
  audio: {
    play: "Dengar",
    runTitle: "Klik untuk dengar dan lihat romaji",
    auto: "auto",
    browserVoice: "suara pelayar (VOICEVOX tidak dibuka)",
    noVoice: "audio tidak tersedia",
    credit: (credit) => `Suara: ${credit}`,
  },

  // Lecturer Evaluation Mode (Phase 3C)
  nav: { practice: "Latihan", evaluate: "Penilaian Pensyarah" },
  evaluate: {
    cases: "Kes penilaian",
    draft: "DRAF",
    settings: (c) => `Tahap ${c.learner_level} · top-k ${c.top_k} · seed ${c.seed}`,
    pickCase: "Pilih satu kes di sebelah kiri.",
    meaningMs: "Maksud (BM)",
    meaningEn: "Maksud (EN)",
    learnerInput: "Input pelajar",
    reference: "Jawapan rujukan",
    show: "Tunjuk",
    hide: "Sembunyi",
    note: "Nota",
    runTier1: "Jalankan Tier 1",
    nextTier: "Tier seterusnya",
    runAll: "Jalankan semua tier",
    reset: "Set semula",
    revised: "Cubaan disemak (pilihan)",
    revisedHint: "Taip ayat lain untuk melihat laluan 'Betul!' atau petunjuk baharu.",
    sendRevised: "Hantar cubaan",
    learner: "Pelajar (skrip kes)",
    lecturer: "Pensyarah",
    helpBubble: "Tier seterusnya diminta.",
    progress: (tier, s) => `Menjana Tier ${tier}/3… ${s} s`,
    ended: (status) => (status === "solved" ? "Item selesai: betul." : "Item selesai: pembetulan penuh ditunjukkan."),
    turnTime: (ms) => `${(ms / 1000).toFixed(1)} s`,
    inspector: "Pemeriksa RAG & Tahap",
    noTurn: "Jalankan Tier 1 untuk melihat butiran. Klik mana-mana jawapan tutor untuk memeriksanya.",
    tabs: { sources: "Sumber", level: "Tahap", scaffold: "Scaffold", system: "Sistem", raw: "Mentah" },
    query: "Pertanyaan carian",
    grammarPoints: "Titik tatabahasa (penulisan semula)",
    levelFilter: "Penapis tahap",
    none: "tiada",
    learnerLevel: "Input pelajar",
    tutorLevel: "Ayat tutor (Tier 3)",
    tutorLevelLater: "Dianggar apabila pembetulan penuh ditunjukkan.",
    aboveLevel: "Amaran: ayat tutor di atas tahap pelajar.",
    unavailable: (reason) => `Pengelas tidak tersedia: ${reason}`,
    classifierModel: "Model pengelas",
    prompt: "Prompt (mesej kepada model)",
    rawOutput: "Output mentah model",
    noRaw: "Tiada (jawapan tetap, model tidak dipanggil).",
    rawFailed: "Prompt tidak dapat dimuatkan.",
    // Replay of a saved run (scripts/eval/run_cases.py)
    replay: "Ulang tayang",
    live: "Langsung (model dipanggil)",
    runOption: (r) => `${new Date(r.created_at).toLocaleString("ms-MY", { dateStyle: "short", timeStyle: "short" })}`
      + ` · ${r.cases_done}/${r.cases_total} kes${r.complete ? "" : " (tidak lengkap)"}`,
    noRuns: "Tiada larian tersimpan. Jalankan scripts/eval/run_cases.py.",
    replayBanner: (run) => `Ulang tayang larian tersimpan · ${new Date(run.created_at).toLocaleString("ms-MY")}`
      + ` · ${run.models.llm_model} (${(run.models.llm_digest || "?").slice(0, 12)}) · seed ${run.seed}`
      + ` · ${run.explain_lang === "en" ? "English" : "BM"} · model tidak dipanggil`,
    notInRun: "Kes ini tiada dalam larian tersimpan ini.",
    failedInRun: (e) => `Kes ini gagal semasa larian disimpan: ${e}`,
    replayDone: "Semua tier tersimpan telah ditunjukkan.",
    savedTime: (s) => `${s.toFixed(1)} s (masa asal)`,
    // Export and print
    csvLive: "CSV semua kes (item terbaru setiap kes dalam log)",
    csvRun: "CSV semua kes dalam larian tersimpan ini",
    printAllHint: "Pilih larian tersimpan di atas untuk mencetak semua kes.",
  },

  report: {
    live: (date) => `Sesi langsung · dicetak ${date.toLocaleString("ms-MY")}`,
    run: (run) => `Larian tersimpan ${run.run_id} · ${new Date(run.created_at).toLocaleString("ms-MY")}`
      + ` · ${run.explain_lang === "en" ? "English" : "BM"}`,
    category: "Kategori ralat",
    retrieval: "Carian RAG",
    sources: "Sumber",
    model: "Model",
    turn: "Giliran",
    attempt: "cubaan",
    help: "minta bantuan",
    solved: "Betul!",
    learnerText: "Ayat pelajar",
    judged: "Penilaian",
    correct: "betul",
    notCorrect: "belum betul",
    message: "Mesej tutor",
    sentence: "Ayat (Tier 3)",
    romaji: "Romaji",
    meaning: "Maksud",
    learnerLevel: "Tahap ayat pelajar",
    tutorLevel: "Tahap ayat tutor",
    guard: "Pengawal bocoran",
    leak: "bocoran dikesan",
    noLeak: "tiada bocoran",
    regenerated: "dijana semula",
    replaced: "diganti dengan jawapan rujukan",
    warnings: "Amaran",
    none: "tiada",
    generatedBy: "Dijana oleh",
    time: "Masa",
    notRun: "Kes ini belum dijalankan.",
  },

  generating: (s) => `Menjana… ${s} s`,
  doneIn: (s) => `Siap dalam ${s} s`,
  sourceLink: "Sumber asal",
  score: "skor",

  // Errors: Malay first, then the server's own message.
  error: (status, message) => {
    const lead = {
      0: "Pelayan tidak dapat dihubungi. Pastikan backend sedang berjalan.",
      404: "Tidak dijumpai.",
      409: "Tindakan ini tidak dibenarkan sekarang.",
      422: "Input tidak sah.",
      502: "Model memberi jawapan yang tidak dapat dibaca. Cuba lagi.",
      503: "Ollama atau indeks tidak tersedia. Buka Ollama dan cuba lagi.",
    }[status] ?? "Ralat pelayan.";
    return status ? `${lead} (${status}: ${message})` : `${lead} (${message})`;
  },
};
