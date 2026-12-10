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

  generating: (s) => `Menjana… ${s} s`,
  doneIn: (s) => `Siap dalam ${s} s`,
  sourceLink: "Sumber asal",
  score: "skor",

  // Errors: Malay first, then the server's own message.
  error: (status, message) => {
    const lead = {
      0: "Pelayan tidak dapat dihubungi. Pastikan backend sedang berjalan.",
      409: "Tindakan ini tidak dibenarkan sekarang.",
      422: "Input tidak sah.",
      502: "Model memberi jawapan yang tidak dapat dibaca. Cuba lagi.",
      503: "Ollama atau indeks tidak tersedia. Buka Ollama dan cuba lagi.",
    }[status] ?? "Ralat pelayan.";
    return status ? `${lead} (${status}: ${message})` : `${lead} (${message})`;
  },
};
