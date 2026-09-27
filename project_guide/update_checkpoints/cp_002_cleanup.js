window.addCheckpoint({
    id: "CP-002",
    date: "2026-09-27 08:55",
    version: "v2.1.0-CLEANUP",
    badge: "CLEANUP & DOCS",
    badgeColor: "#1f6feb",
    title: "Pembersihan Direktori Menyeluruh & Panduan Project Master",
    summary: "Restrukturisasi root workspace, pembersihan script temporer, update dashboard status, dan pembuatan Single-Page Application Master Documentation.",
    details: [
        {
            category: "Pembersihan Workspace",
            items: [
                "Memindahkan seluruh scratch/fix scripts ke dev_tools/archive/.",
                "Mengorganisir dokumentasi markdown legacy ke docs/xray/.",
                "Memindahkan zip backup lama ke archive/.",
                "Menyelaraskan .gitignore untuk mengecualikan file cache (.coverage, .mypy_cache, __pycache__)."
            ]
        },
        {
            category: "Control Panel & CLI Help",
            items: [
                "Pembaruan dashboard 'ai status' dengan section 'Available Tools & Modules' sebagai panduan langsung bagi pengguna.",
                "Pembaruan bridge CLI root help untuk menyajikan seluruh modul lengkap (ask, cmd, ai status, ai mon, toolkit, xray, gitx)."
            ]
        },
        {
            category: "Master Project Documentation",
            items: [
                "Pembuatan index.html modern dengan sidebar navigasi interaktif, fitur pencarian instan, dan panduan lengkap untuk SEMUA command.",
                "Sistem checkpoint dinamis berbasis script injection yang aman untuk protokol lokal (file://)."
            ]
        }
    ]
});
