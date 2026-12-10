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
      unparsed: "output model tidak dapat dibaca, dianggap salah",
    },
    notJudged: "Tidak dinilai: anda minta bantuan",
    judgedLine: (verdict, by) => `${verdict} · dinilai oleh ${by}`,
    llmSaidCorrect: "model AI sendiri berkata betul",
    focus: (f) => `fokus: ${f}`,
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
