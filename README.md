# General SDLC Agent Harness (v4.0 · Zero-NIH Community-Standard Edition)

**1 thư mục gọn nhẹ (`harness/`)** biến ngay cả **1 câu mô tả mơ hồ của người không chuyên lập trình** thành **sản phẩm chạy thật, chuẩn production, không AI slop** — tuân thủ triệt để nguyên tắc **Zero-NIH (Không tự chế công cụ khi cộng đồng GitHub đã có chuẩn tốt nhất)**:

* **Loại bỏ ~89% script Python tự chế trong `harness/tools/`** (`6,380` dòng v3.4 → **`<700` dòng `tools/`**), thay hoàn toàn bằng các công cụ mã nguồn mở top đầu cộng đồng:
  * **`pbakaus/impeccable`** (`117.7K★`, Apache-2.0): Quét DOM render sống (`impeccable detect <url>`) bắt chữ `<12px`, tương phản thấp `<4.5:1`, phân cấp chữ phẳng, màu gradient tím-xanh AI slop.
  * **`ast-grep/ast-grep`** (`16.7K★`, MIT): 8 luật AST YAML khai báo (`harness/rules/*.yml`) bắt dev-jargon trên UI người dùng, `<input type="file">` và `<select>` thô, `<Tabs.Tab>` sai selector Base UI, WebSocket vứt bỏ binary bytes, và adapter giả mạo kế thừa `Demo*`.
  * **`astral-sh/ruff`** (`51.5K★`, MIT) + **`oxc-project/oxc` (`oxlint`, `23.6K★`, MIT)**: Kiểm tra lỗi tĩnh & độ phức tạp hàm tức thì (`<500ms`, viết bằng Rust).
  * **`nicobailon/visual-explainer`** (`11.3K★`, MIT) + **`tomasz-tomczyk/crit`** (`1.36K★`, MIT): Xuất báo cáo HTML trực quan (`docs/LAST_HANDOFF.html`) và duyệt kế hoạch/tài liệu trên trình duyệt — 0 dòng script tạo HTML tự chế.
  * **`Fission-AI/OpenSpec` (`@fission-ai/openspec` v2.3+)** + **Kiến trúc Chống Quên 4 Ngăn (`Zero-Daemon Anti-Amnesia`)**: Quản lý đặc tả sống (`openspec/specs/`), tác vụ đang mở (`openspec/changes/<slug>/`), bàn giao ghi đè 5 mục (`docs/HANDOFF.md` `<=35` dòng), và sổ biên nhận kiểm thử đã dọn dẹp (`docs/OPS_RECEIPTS.md` kèm `Invalidated-If`) — tự động kiểm chứng qua `check_gate.py`, 0 daemon nền, 0 lỗi khóa SQLite/port trên Windows.
  * **`@playwright/test`** (`101K★`) + **`Maestro`** (`16.5K★`) + **`@mcpjam/inspector` & `@modelcontextprotocol/conformance`**: Kiểm thử luồng người dùng thật từ UI → API → DB → Log trên Web, Mobile và ChatGPT/MCP.

---

## 1. Kiến trúc Tinh Gọn v4.0 (`harness/`)

```text
harness/
├── README.md                          # Tài liệu này
├── MANIFEST.json                      # Metadata chuẩn v4.0.0 (7 agent, OSS rules, hooks, templates)
├── TOOLKIT_RADAR.md                   # Bộ Đồ Nghề Sống (Golden Stack + Adopt-vs-Keep >=3/5 tiêu chí)
├── RESEARCH_REPORT_2026.md            # Bằng chứng nghiên cứu xã hội & GitHub (tới 27/11/2026)
├── sgconfig.yml                       # Cấu hình chuẩn cho `ast-grep`
├── rules/                             # Luật AST YAML khai báo (thay cho hàng nghìn dòng parser tự chế!)
│   ├── tsx-base-ui-tab-data-selected.yml
│   ├── tsx-dev-jargon-in-ui.yml
│   ├── tsx-raw-file-input.yml
│   ├── tsx-raw-select.yml
│   ├── tsx-empty-catch.yml
│   ├── py-ws-discarded-bytes.yml
│   ├── py-potemkin-demo-subclass.yml
│   └── py-silent-fallback-in-adapter.yml
├── hooks/
│   └── hook_engine.py                 # Chỉ giữ tác vụ stateful runtime mà linter tĩnh không làm được:
│                                      #   PreToolUse: chặn đọc .env/.ssh/.aws + chặn `ask_question` khi
│                                      #               chạy `/goal` (`HARNESS_UNATTENDED=1`) + 2-strike breaker
│                                      #   PostToolUse / PreInvocation: đếm drift chưa chạy test + nhắc Handoff 2 lớp
│                                      #   Stop: chặn kết thúc sớm khi sửa code mà chưa chạy kiểm chứng
├── tools/
│   ├── check_gate.py                  # Trình điều phối 1 lệnh gọi thật `ruff` + `ast-grep` + `impeccable` + `oxlint`
│   ├── diff_guard.py                  # Kiểm tra AGENTS.md <=100 dòng, feature_list.json, shelfware UI & xóa test
│   └── safety_rules.py                # Luật bảo mật Tier-0/Tier-3 cho lệnh shell và khóa `.env*`
├── skills/                            # 5 kỹ năng SDLC chuẩn 2026 (gọn nhẹ, nạp theo nhu cầu)
│   ├── sdlc-00-router/SKILL.md
│   ├── sdlc-01-intake-research/SKILL.md
│   ├── sdlc-02-prototype-build/SKILL.md
│   ├── sdlc-03-whitebox-audit/SKILL.md
│   └── sdlc-04-ratchet-compound/SKILL.md
├── install.py / install.ps1 / install.sh # Đồng bộ skills + cài hooks cho AGY, Claude, Codex, Cursor, Gemini, Copilot, Windsurf
└── adapters/ · templates/ · eval/ · tests/
```

---

## 2. Quy Trình 8 Bước Chuẩn Thực Chiến (Từ 1 Câu Prompt Mơ Hồ -> Sản Phẩm Dùng Thật)

1. **Research Frontier Đa Lớp — Chống Bias & Chống SEO (`sdlc-01`):** Chỉ chọn 2–3 tool đúng lớp từ `TOOLKIT_RADAR.md` Mục `0`: `Parallel` / `Exa` (web & benchmark độc lập), `GitHub` + `DeepWiki` + `Grep.app` + `Context7` (code thật, kiến trúc repo & docs chuẩn version), và `last30days` / `agent-reach` (phản hồi kỹ sư 30 ngày). Hỗ trợ cả chế độ **`Research-Only`** độc lập không cần tạo Spec xây app.
2. **Tái Sử Dụng Triệt Để — Cấm Tự Chế (`Zero NIH`):** Dùng lại thành phần có sẵn → cài đặt registry chính thức (`shadcn/ui` + `@base-ui/react`, `cosscom/ui`, `Better Auth`, `FastAPI`/`Hono`) hoặc clone/fork repo MIT/Apache-2.0.
3. **Tự Suy Luận AC Theo Câu Chuyện Người Dùng & Kiến Trúc Production:** Rút ra bảng `KEEP / CUT` + `Out of Scope`, danh sách **AC dễ hiểu (`AC-1..N`)**, và nền tảng chuẩn production (phân tách tenant, hàng đợi nền có retry, DB migration, 5 trạng thái UI).
4. **Hỏi Thông Minh & Không Treo Khi Chạy Tự Động (`/goal`):** Tự quyết ~98% lựa chọn kỹ thuật kèm nhật ký `Ruling:` trong `docs/DECISIONS_NEEDED.md`; chế độ `HARNESS_UNATTENDED=1` tự chặn `ask_question` để không bao giờ treo chờ người dùng.
5. **Xem Trước Sớm Ở Mốc ~20% (`sdlc-02`):** Bật server chạy nền (`IsDaemon=true`) + chụp ảnh Desktop/Mobile + quét `impeccable detect <url>` ngay từ Slice 1.
6. **Kiểm Thử Luồng Người Dùng Thật Đa Bề Mặt (`sdlc-03`):** Web/Mobile-Web bằng `@playwright/test` (`UI → API → DB → Log`), Mobile bằng `Maestro`/`Patrol`, MCP/ChatGPT bằng `@modelcontextprotocol/conformance` + `@mcpjam/inspector`.
7. **Red-Team Độc Lập Không Tự Bào Chữa (`Gate 5`):** Agent ngữ cảnh sạch (ưu tiên chéo model `codex exec` / `claude -p`) chấm tách biệt 2 trục (`UX/AC` & `Production/Security`); tác giả bắt buộc sửa code chứ không được cãi bằng lời.
8. **Bàn Giao 2 Lớp Theo Tỉ Lệ Tác Vụ (`S` / `M` / `L`, `<400 chữ`):** Lớp 1 dùng ngôn ngữ đời thường (0 thuật ngữ code); `S` xuất biên nhận 5 dòng, `M` dùng trực tiếp ảnh bước chạy Playwright (`test-results/storyboard/WALKTHROUGH.md` gitignored + Artifact trình chiếu IDE), `L` bổ sung báo cáo trực quan `visual-explainer` / `crit` trong `<details>`.

---

## 3. Bộ Lệnh Vận Hành Hằng Ngày

* **Khởi tạo Đặc tả Sống `OpenSpec` cho dự án lớn/nhiều phiên (`M`/`L`):** `openspec init --tools "antigravity,claude,codex" --scope project --no-animation`
* **Đồng bộ Skills & Hooks vào dự án:** `python -B harness/install.py --target . --agents agy --force`
* **Kiểm tra đồng bộ Harness & Hooks:** `python -B harness/install.py --target . --agents agy --check --require-hooks`
* **Cổng kiểm tra nhanh khi sửa nhỏ `S` (`<2s`):** `python -B harness/tools/check_gate.py --root . --fast`
* **Cổng kiểm tra toàn diện + quét giao diện sống (Local `M`/`L`):** `python -B harness/tools/check_gate.py --root . --url http://127.0.0.1:8090 --strict-all`
* **Cổng hậu kiểm sau triển khai thật (`G4-Canary` Staging/Prod):** `python -B harness/tools/check_gate.py --root . --strict-all --require-all-verified --canary-url https://your-live-domain.com`
* **Cổng kiểm tra trên dự án đang chạy lâu năm (Brownfield `M`/`L`):** `python -B harness/tools/check_gate.py --root . --url http://127.0.0.1:8090 --strict-all --changed-only`
* **Chạy kiểm thử tự kiểm chứng Harness:** `python -B -m unittest discover -s harness/tests -v`

---

## 4. Bộ 4 Remote MCP Research Miễn Phí Khuyên Dùng (Keyless — Cắm 1 Lần Dùng Cho Mọi Dự Án)

Thêm vào `mcp_config.json` (Antigravity/Claude/Cursor) để `sdlc-01` chạy hết công suất mà không cần API key:

```json
{
  "mcpServers": {
    "parallel": { "type": "http", "url": "https://mcp.parallel.ai/mcp" },
    "exa":      { "type": "http", "url": "https://mcp.exa.ai/mcp" },
    "deepwiki": { "type": "http", "url": "https://mcp.deepwiki.com/mcp" },
    "grep-app": { "type": "http", "url": "https://mcp.grep.app" }
  }
}
```
*(Kết hợp cùng `github` MCP, `context7` MCP và `last30days` CLI có `yt-dlp` trên `PATH` — chi tiết xem `TOOLKIT_RADAR.md` Mục `0`.)*
