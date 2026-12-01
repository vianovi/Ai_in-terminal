window.addCheckpoint({
    id: "CP-003",
    date: "2026-09-27",
    version: "v2.1.0-STABLE",
    badge: "ROOT COMMANDS AUDITED",
    badgeColor: "#8957e5",
    title: "Deep Audit & Upgrade 5 Root Commands",
    summary: "Refactoring mendalam dan Unit Testing ekstensif untuk 5 Root Command (ask, cmd, ai, toolkit, xray). Setiap perintah dipindai secara struktural (Stage 1), diaudit untuk perbaikan arsitektur/bug (Stage 2), dan divalidasi dengan Cross-Review Pro serta Unit Test Flash (Stage 3).",
    details: [
        {
            category: "Branch 'ask' (AI Chat & QnA)",
            items: [
                "Bug exit-blocking pada KeyboardInterrupt (Ctrl+C) diperbaiki: memutus chat-loop secara instan tanpa iterasi berlebih.",
                "Hardcoded prompts diekstrak menjadi modul eksternal (prompt_api_compact, prompt_api_summarize) untuk memisahkan logic dari text.",
                "Penyederhanaan top-level imports.",
                "53 Test divalidasi."
            ]
        },
        {
            category: "Branch 'cmd' (Shell Generator)",
            items: [
                "Memperbaiki edge case saat Gemini mengembalikan JSON null, mencegah literal string 'None' (fallback ke empty string).",
                "Menghilangkan eksekusi ganda pada safety check dengan mengembalikan objek utuh (SafetyDecision).",
                "Memperbaiki logic fallback model lokal (Ollama) dengan merekonstruksi prompt system yang benar dan memperbaiki presedensi regex _grab().",
                "43 Test divalidasi."
            ]
        },
        {
            category: "Branch 'ai' (System Daemon & Registry)",
            items: [
                "Perbaikan standar type hint argument parsing dari list[Any] menjadi list[str] di subcommand 'run'.",
                "Identifikasi code smell (deferred): circular imports pada modul 'mon' yang membutuhkan refaktor mandiri dan ad-hoc flag parsing pada 'gitx'.",
                "28 Test divalidasi."
            ]
        },
        {
            category: "Branch 'toolkit' (Network & Utils)",
            items: [
                "Fix fatal timeout aiohttp pada unduhan file raksasa (total=0 limit applied).",
                "Proteksi target_path saat proses resume (mencegah penulisan data sisa ke nama file yang baru dideteksi dari header server HTTP 206).",
                "Memperbaiki indeks argument parser agar tidak menangkap flag (--out) sebagai URL sasaran.",
                "UI renderer untuk status sertifikat SSL usang diprioritaskan menjadi status kritis.",
                "60 Test divalidasi."
            ]
        },
        {
            category: "Branch 'xray' (Forensics & OSINT)",
            items: [
                "Mencegah infinite loop iterasi argument pada strings extraction ketika diberikan opsi malformed (--limit).",
                "Penambahan proteksi urllib.parse.quote untuk API request ke HIBP guna menangani karakter sensitif pada email (seperti tanda '+').",
                "Identifikasi perbaikan async/wrapper untuk subprocess (whois, dns) sebagai next-step (deferred).",
                "34 Test divalidasi."
            ]
        }
    ]
});
