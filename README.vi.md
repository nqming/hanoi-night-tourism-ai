<div align="center">

# 🌙 Hanoi Night-Tourism AI

### Nền tảng Du lịch Thông minh & Kinh tế Đêm Hà Nội ứng dụng Two-Tower Contrastive Learning, Tối ưu hóa Lộ trình TOPTW Chống Quay Đầu & Trợ lý ảo RAG Giọng nói

<p>
  <a href="https://github.com/nqming/hanoi-night-tourism-ai/actions/workflows/ci-cd.yml">
    <img src="https://github.com/nqming/hanoi-night-tourism-ai/actions/workflows/ci-cd.yml/badge.svg" alt="CI/CD Pipeline" />
  </a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat&logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/PyTorch-Two--Tower%20Contrastive-EE4C2C?style=flat&logo=pytorch&logoColor=white" alt="PyTorch" />
  <img src="https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Docker-Ready-2496ED?style=flat&logo=docker&logoColor=white" alt="Docker" />
  <img src="https://img.shields.io/badge/Dataset-486%20Hanoi%20POIs-F59E0B?style=flat" alt="486 POIs" />
  <img src="https://img.shields.io/badge/License-MIT-10B981?style=flat" alt="MIT License" />
</p>

<p>
  <a href="README.md">🇬🇧 English</a> &nbsp;|&nbsp; <strong>🇻🇳 Tiếng Việt</strong>
</p>

<p>
  <a href="#-tổng-quan">Tổng quan</a> •
  <a href="#-tính-năng-nổi-bật">Tính năng</a> •
  <a href="#%EF%B8%8F-kiến-trúc-hệ-thống">Kiến trúc</a> •
  <a href="#-phương-pháp--công-thức">Phương pháp</a> •
  <a href="#-kết-quả-thực-nghiệm">Benchmark</a> •
  <a href="#-khởi-chạy-nhanh">Khởi chạy nhanh</a> •
  <a href="#-cicd--docker">CI/CD & Docker</a>
</p>

</div>

---

## 🎯 Tổng quan

**Hanoi Night-Tourism AI** là nền tảng web du lịch thông minh hoàn chỉnh được xây dựng nhằm giải quyết **Bài toán số 15: Phát triển du lịch thông minh và kinh tế đêm tại Hà Nội** — hướng tới mục tiêu đón **12 triệu lượt khách quốc tế vào năm 2030** thông qua việc số hóa đồng bộ hệ sinh thái dịch vụ đêm và cá nhân hóa trải nghiệm du khách.

Thay vì các danh sách gợi ý tĩnh hay tìm kiếm từ khóa rời rạc, hệ thống kết hợp 4 trụ cột công nghệ:
1. **Mô hình Two-Tower Contrastive Learning (PyTorch Dual-Encoder)** huấn luyện bằng hàm mất mát **Symmetric InfoNCE kết hợp Hard-Negative Mining**, ánh xạ nhu cầu du khách và điểm đến Hà Nội vào cùng không gian vector $\mathbb{R}^{64}$.
2. **Thuật toán Tối ưu Lộ trình có Khung thời gian Chống Quay Đầu (TOPTW)** hỗ trợ khung giờ xuyên đêm (`17:00 → 05:00 (+1)`) và duyệt hoán vị tối ưu để du khách luôn trải nghiệm điểm gần vị trí xuất phát trước, không đi vòng ngược lại.
3. **Bản đồ số Đa màu Tách làn Song song (Leaflet + OpenStreetMap + OSRM)** tích hợp định vị GPS thực tế, tìm kiếm địa chỉ tự do và tự động tách làn song song khi các chặng đường trùng nhau.
4. **Trợ lý ảo RAG Song ngữ tích hợp Giọng nói (Web Speech API)** hỗ trợ nói (`🎙️`) và nghe (`🔊`) trực tiếp bằng Tiếng Việt/Tiếng Anh với cơ chế lọc cứng theo loại hình, giờ mở cửa sau 0h và ngân sách.

---

## ✨ Tính năng nổi bật

| Tính năng | Mô tả chi tiết |
| :--- | :--- |
| 🧠 **Two-Tower Contrastive Learning** | Kiến trúc Residual Dual-Encoder bằng PyTorch chiếu truy vấn song ngữ + ngữ cảnh (giờ, ngân sách, thời tiết) và đặc trưng điểm đến vào không gian L2-normalized. Hỗ trợ **Zero-Shot Cold-Start** cho sự kiện đêm mới thêm vào. |
| 🧭 **Bộ giải TOPTW Chống Quay Đầu** | Beam Search đa mục tiêu + duyệt hoán vị chính xác ($k!$) & 2-Opt. Tuân thủ nghiêm ngặt giờ mở cửa qua nửa đêm (`00:00–05:00`), ngân sách, thời tiết (ưu tiên trong nhà khi trời mưa) và thứ tự khoảng cách từ điểm xuất phát. |
| 🎨 **Định tuyến Đa màu Tách làn Song song** | Mỗi chặng (`S → #1`, `#1 → #2`, ...) hiển thị bằng một màu riêng biệt theo tuyến phố thực tế qua **OSRM**, và chuyển sang **BRouter** hoặc **Valhalla** khi OSRM chậm hoặc không kết nối được. Đường đã tải được nhớ trong trình duyệt, và mỗi lúc chỉ gửi tối đa hai yêu cầu. Các chặng đi chung phố nằm song song cạnh nhau, cách đều ở mọi mức phóng to. Chặng dưới 300 m và phố đi bộ dùng tuyến đi bộ; nét chấm là đoạn phải đi bộ. |
| 📍 **Điểm xuất phát Linh hoạt** | Hỗ trợ **Định vị GPS trình duyệt** (kèm giải mã địa chỉ Nominatim), **tự nhập địa chỉ bất kỳ tại Hà Nội**, và **chấm trực tiếp / kéo thả điểm `S`** trên bản đồ. |
| 🎙️ **Trợ lý ảo RAG & Giọng nói Song ngữ** | Truy xuất ngữ nghĩa trực tiếp từ không gian vector Contrastive Learning với bộ lọc chặt theo ý định (VD: *"Sau 0h đêm đi ăn gì với tài chính 50k?"* → chỉ trả về quán ăn `night_food` mở sau `00:00 (+1)` giá `≤ 50.000đ`), kèm Mic & Loa đọc tự động. |
| 🗺️ **486 Điểm đến Thực tế tại Hà Nội** | Crawler tự động tổng hợp từ **OpenStreetMap Overpass API** + **Wikipedia REST API** + 60 điểm kinh tế đêm biểu tượng (**422 điểm Kinh tế đêm** tại 40 phường, xã theo địa giới từ 7/2025), hỗ trợ Admin CRUD trực tiếp trên Web. |
| 📅 **Lịch mở cửa theo ngày** | Chọn ngày đi hoặc hỏi trợ lý “thứ 7 này”, “tối mai”: nơi nghỉ ngày đó không được xếp vào lịch trình. Ngày mở cửa đọc từ `opening_hours` của OpenStreetMap hoặc tra tay kèm nguồn ([data/place_hours.py](data/place_hours.py)). Nơi chưa rõ thì ghi “chưa rõ ngày nghỉ, nên gọi trước”, không đoán. Có nhắc khi trúng Tết và ngày lễ. |
| 🔁 **Đổi, bỏ, thêm điểm dừng** | Mỗi điểm dừng có danh sách nơi thay thế vẫn vừa giờ và ngân sách; giờ đi, tuyến đường và so sánh được tính lại, có thể hoàn tác. Nơi tự thêm mà đóng cửa hoặc vượt ngân sách thì có cảnh báo. |
| 🔗 **Chia sẻ & lưu lịch trình** | Đường link chứa sẵn các điểm dừng, không cần tài khoản và không gửi gì lên máy chủ. Điểm xuất phát chỉ được kèm khi bạn đồng ý. Lịch trình đã lưu nằm trong trình duyệt. |
| 🌦️ **Dự báo thời tiết thật** | Lấy từ [Open-Meteo](https://open-meteo.com/) (miễn phí, không cần khóa, tối đa 16 ngày tới). Trời có thể mưa thì ưu tiên nơi trong nhà; bạn vẫn tự chọn được. |
| 🚩 **Báo thông tin sai** | Khách báo nơi đã đóng cửa, sai giờ hoặc sai vị trí. Người quản trị xem, sửa ngày giờ mở cửa rồi đánh dấu đã xử lý; báo cáo không tự thay đổi dữ liệu. |
| 🌐 **Giao diện Việt – Anh** | Đổi bằng nút trên đầu trang hoặc thêm `?lang=en`. Câu chữ nằm trong [frontend/i18n.js](frontend/i18n.js), có kiểm thử báo khi thiếu bản dịch. |
| 📊 **Dashboard Đánh giá & Thống kê** | Trực quan hóa bằng Chart.js: đường cong hội tụ InfoNCE Loss, biểu đồ so sánh Benchmark (`NDCG@10`, `MRR`, `Recall@K`, `Cold-Start Hit@10`) và bảng so sánh Trước & Sau tối ưu lộ trình. |

---

## 🏗️ Kiến trúc hệ thống

```mermaid
flowchart LR
    subgraph Data["1. Pipeline Thu thập Dữ liệu Tự động"]
        OSM["OpenStreetMap\nOverpass API"] --> CRAWL["crawl_hanoi_pois.py"]
        WIKI["Wikipedia VI/EN\nREST API"] --> CRAWL
        CUR["60 Điểm Kinh tế đêm\nBiểu tượng Hà Nội"] --> CRAWL
        CRAWL --> DB[("486 Điểm đến Hà Nội\nJSON / CSV")]
    end

    subgraph ML["2. Lõi Contrastive Learning & Tối ưu TOPTW"]
        DB --> FE["TF-IDF + SVD Song ngữ\n& Đặc trưng Thời gian Tuần hoàn"]
        FE --> TT["PyTorch Two-Tower\nDual-Encoder (InfoNCE)"]
        TT --> EMB[("Vector Embedding\nL2-Normalized R^64")]
        EMB --> TOPTW["Bộ giải TOPTW\nChống Quay Đầu"]
        EMB --> RAG["Trợ lý ảo RAG\nSong ngữ"]
    end

    subgraph App["3. FastAPI + Giao diện Web Tương tác"]
        TOPTW --> API["FastAPI REST Server\n(/api/recommend, /optimize,\n/chat, /pois, /metrics)"]
        RAG --> API
        DB <--> API
        API <--> UI["Web App\nLeaflet + OSRM + Chart.js\n+ Web Speech Voice AI"]
    end
```

---

## 🔬 Phương pháp & Công thức

### 1. Học tương phản Hai nhánh (Two-Tower Contrastive Learning)

Với mỗi batch gồm $B$ bộ ba $`\{(\mathbf{x}_i^{\text{ctx}}, \mathbf{x}_i^{+}, \mathbf{x}_i^{-})\}_{i=1}^B`$, trong đó $`\mathbf{x}_i^{-}`$ là mẫu **Hard Negative** (điểm đóng cửa trước khung giờ đêm yêu cầu, vượt ngân sách, sai loại hình hoặc ngoài trời khi trời mưa), hai nhánh Context Tower $`f_\theta`$ và POI Tower $`g_\phi`$ tạo ra các vector chuẩn hóa đơn vị $`\mathbf{u}_i, \mathbf{v}_i^+, \mathbf{v}_i^- \in \mathbb{S}^{63}`$.

Mô hình tối ưu hàm mất mát **Symmetric InfoNCE** (với nhiệt độ học được $\tau$) kết hợp **Hard-Negative Margin Penalty**:

$$
\mathcal{L}_{\text{c2p}} = -\frac{1}{B}\sum_{i=1}^{B} \log \frac{\exp(\mathbf{u}_i^\top \mathbf{v}_i^+ / \tau)}{\sum_{j=1}^{B}\exp(\mathbf{u}_i^\top \mathbf{v}_j^+ / \tau) + \sum_{k=1}^{B}\exp(\mathbf{u}_i^\top \mathbf{v}_k^- / \tau)}
$$

$$
\mathcal{L}_{\text{total}} = 0.65\,\mathcal{L}_{\text{c2p}} + 0.35\,\mathcal{L}_{\text{p2c}} + \lambda \cdot \frac{1}{B}\sum_{i=1}^{B}\max\big(0,\, m - (\mathbf{u}_i^\top \mathbf{v}_i^+ - \mathbf{u}_i^\top \mathbf{v}_i^-)\big)
$$

### 2. Hàm mục tiêu Tối ưu Lộ trình Ngày – Đêm (TOPTW)

Trên tập Top-K ứng viên từ Contrastive Learning, bộ giải tìm hành trình có thứ tự $\mathcal{P} = (p_1, \dots, p_m)$ tối đa hóa:

$$
U(\mathcal{P}) = \sum_{p \in \mathcal{P}} \text{sim}(\mathbf{u}, \mathbf{v}_p) + \alpha\,\text{Diversity}(\mathcal{P}) + \beta\,\text{NightStops}(\mathcal{P}) + \gamma\,\mathbb{I}_{\text{near-start}}(p_1) - \eta_1\,\text{Dist}(\mathcal{P}) - \eta_2\,\text{Wait}(\mathcal{P}) - \eta_3\,\text{Backtrack}(\mathcal{P})
$$

thỏa mãn chặt chẽ khung giờ mở cửa xuyên đêm ($t \in [6.0, 30.0]$ với $24.0 = 00\text{:}00\text{ (+1)}$) và tổng ngân sách $\sum_{p \in \mathcal{P}} \text{cost}(p) \le B_{\max}$.

---

## 📊 Kết quả Thực nghiệm

### 1. Câu hỏi tự nhiên (thước đo chính)

**60 câu hỏi viết tay** theo cách du khách hay hỏi ([data/eval/independent_queries.json](data/eval/independent_queries.json)), không dùng mẫu câu hay luật chấm của dữ liệu huấn luyện, chạy qua đúng bộ phân tích câu hỏi của trợ lý. Trọng số kết hợp được chọn trên 35 câu `dev` riêng.

| Hệ thống | Có đáp án đúng trong 4 gợi ý | Recall@4 | MRR@4 | NDCG@4 |
| :--- | :---: | :---: | :---: | :---: |
| Popularity Baseline | 6.7% | 5.4% | 0.0347 | 0.0383 |
| Chỉ Two-Tower | 35.0% | 19.9% | 0.2528 | 0.1883 |
| Chỉ từ khóa (TF-IDF) | 83.3% | 62.8% | 0.6569 | 0.5892 |
| **Trợ lý hoàn chỉnh (Two-Tower + từ khóa + bộ lọc)** | **96.7%** | **85.7%** | **0.9361** | **0.8624** |

> **Nhận xét:** Two-Tower học được mức phù hợp chung (loại hình, giờ, giá, thời tiết) nhưng không nhận ra món ăn hay loại hình biểu diễn cụ thể, nên một mình nó kém hơn tìm theo từ khóa. Kết hợp cả hai cho kết quả tốt nhất. Bộ câu hỏi do người phát triển viết, còn nhỏ; nên bổ sung câu hỏi thật của người dùng.

### 2. Câu hỏi mô phỏng

300 ngữ cảnh sinh tự động trên **206 điểm đến** (không tính 49 điểm nhỏ không bao giờ được gợi ý), gồm **30 điểm Cold-Start** chưa từng xuất hiện khi huấn luyện. Câu chữ không trùng với tập huấn luyện, nhưng đáp án vẫn theo **cùng một luật chấm**, nên bảng này đo việc mô hình học được luật đó, không phải độ chính xác với người dùng thật.

| Mô hình | Recall@5 | Recall@10 | MRR | NDCG@10 | Thỏa mãn Giờ & Giá @5 | Cold-Start Hit@10 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Popularity Baseline | 0.1327 | 0.1309 | 0.2294 | 0.1205 | 71.7% | 40.8% |
| TF-IDF Content-Based | 0.2487 | 0.2885 | 0.4621 | 0.2829 | 77.5% | 48.3% |
| **Two-Tower Contrastive Learning** | **0.7827** | **0.7739** | **0.9194** | **0.7865** | **95.4%** | **62.2%** |

---

## 🚀 Khởi chạy nhanh

### Cách 1: Dùng Docker Compose (Khuyên dùng)

```bash
git clone https://github.com/nqming/hanoi-night-tourism-ai.git
cd hanoi-night-tourism-ai
docker compose up -d --build
```

Mở trình duyệt truy cập:
- **Giao diện ứng dụng:** `http://localhost:8000`
- **Tài liệu API (Swagger UI):** `http://localhost:8000/docs`

### Cách 2: Chạy trực tiếp bằng Python Local

```bash
git clone https://github.com/nqming/hanoi-night-tourism-ai.git
cd hanoi-night-tourism-ai

# Cài đặt thư viện
pip install -r requirements.txt

# (Tùy chọn) Thêm địa điểm mới từ OpenStreetMap & Wikipedia; giữ nguyên nơi đã có, bỏ qua nơi trùng
python data/crawl_hanoi_pois.py

# (Tùy chọn) Sinh lại dữ liệu và huấn luyện lại mô hình PyTorch
python data/generate_training_pairs.py
python ml/train.py   # tự chạy luôn ml/evaluate_independent.py

# Chạy bộ kiểm thử tự động (90 bài; cần Chrome hoặc Edge cho các bài mở trang web)
python -m unittest discover -s tests -v

# Chạy riêng 20 test case (10 kiểm thử hệ thống, 10 tấn công) và chụp bằng chứng vào docs/test-report
python tests/test_cases.py

# Khởi chạy FastAPI + Web App
cp .env.example .env.local   # rồi điền các khóa bạn cần
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload --env-file .env.local
```

**Quyền quản trị:** thêm, sửa, xóa điểm đến cần biến môi trường `ADMIN_API_KEY` trên máy chủ; giao diện web sẽ hỏi khóa này ở lần ghi đầu tiên (gọi API trực tiếp thì gửi qua header `X-Admin-Key`). Khi chưa đặt, các endpoint này bị tắt. Muốn gọi API từ tên miền khác, khai báo trong `ALLOWED_ORIGINS` (phân tách bằng dấu phẩy).

*(Tùy chọn)* Trợ lý có thể nhờ Claude (`claude-opus-5-6`, đổi bằng `CLAUDE_MODEL`) viết câu trả lời từ các địa điểm đã tìm được. Trên máy cá nhân, chạy `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart` rồi đặt `ANTHROPIC_PROFILE=default`; trên server thì đặt `ANTHROPIC_API_KEY`. Chi phí tính vào tổ chức Claude Console của bạn, tối đa `CLAUDE_DAILY_LIMIT` câu trả lời mỗi ngày (mặc định 200). Khi chưa cấu hình hoặc gọi lỗi, trợ lý dùng câu trả lời có sẵn, miễn phí và không cần mạng.

**Chống lạm dụng:** mỗi người gọi các API AI tối đa 60 lần mỗi phút, gửi 6 báo cáo và nhập sai khóa quản trị 10 lần trong 10 phút; gói gửi lên không quá 512 KB ([backend/protection.py](backend/protection.py)). Kết quả thử tấn công ở [docs/test-report](docs/test-report/README.md).

**Dữ liệu ước tính:** OpenStreetMap không có giá và thường thiếu giờ mở cửa, nên các số này là ước tính, giao diện hiện dấu `~`. Tượng, bia tưởng niệm và chuồng thú (`suggest: false`) vẫn có trên bản đồ và tìm được theo tên, nhưng không bao giờ được tự động gợi ý.

**Lưu dữ liệu quản trị:** mặc định các thay đổi ghi vào `data/processed/hanoi_pois.json`. Trên Render gói miễn phí, file này mất mỗi khi server khởi động lại; hãy đặt `DATABASE_URL` trỏ tới một Postgres (ví dụ [Neon](https://neon.com), gói miễn phí). `/api/health` trả về `"storage": "postgres"` khi đã kết nối.

---

## 🔌 Danh sách REST API

| Phương thức | Endpoint | Chức năng |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Kiểm tra trạng thái hệ thống, số lượng POI và nhiệt độ $\tau$ của mô hình |
| `GET` | `/api/pois` | Tra cứu, lọc 480+ điểm đến Hà Nội theo phường hoặc khu, danh mục, kinh tế đêm, từ khóa |
| `POST` | `/api/pois` | 🔑 Thêm điểm đến / sự kiện đêm mới + mã hóa Zero-Shot Contrastive tức thì |
| `PUT` / `DELETE` | `/api/pois/{id}` | 🔑 Cập nhật hoặc xóa điểm đến và đồng bộ không gian vector AI |
| `POST` | `/api/recommend` | Gợi ý xếp hạng điểm đến bằng Two-Tower Contrastive Learning |
| `POST` | `/api/optimize-itinerary` | Tối ưu lộ trình Ngày – Đêm TOPTW chống quay đầu & so sánh với Baseline |
| `POST` | `/api/chat` | Trợ lý ảo RAG song ngữ (VI/EN) lọc chặt khung giờ sau 0h, loại hình & tài chính |
| `GET` | `/api/metrics` | Trả về đầy đủ chỉ số Benchmark, lịch sử huấn luyện & thống kê dữ liệu |

---

## ⚙️ CI/CD & Docker

Dự án tích hợp sẵn pipeline **GitHub Actions CI/CD** tại `.github/workflows/ci-cd.yml` tự động chạy mỗi khi push code hoặc tạo Pull Request:

1. **Lint & Test (`lint-and-test`):** Kiểm tra mã nguồn bằng `ruff`, chạy toàn bộ `pytest` unit/integration tests và kiểm tra ngưỡng chất lượng mô hình (**ML Quality Gate: `NDCG@10 > 0.65`**, và trợ lý phải đúng ≥ 80% câu hỏi viết tay, hơn hẳn tìm theo từ khóa).
2. **Docker Build & Smoke Test (`docker-build-and-smoke-test`):** Build image `python:3.12-slim` + CPU PyTorch (chạy user `non-root` kèm `HEALTHCHECK`), khởi chạy container thật trên CI và kiểm tra live các API `/api/health`, `/api/recommend`, `/api/optimize-itinerary`.
3. **Tự động phát hành Image (`ghcr.io`):** Tự động gắn tag (`latest`, `sha-<commit>`, `v*`) và đẩy Docker image lên **GitHub Container Registry** (`ghcr.io/nqming/hanoi-night-tourism-ai:latest`).

---

## 👨‍💻 Tác giả & Thông tin Học thuật

- **Tác giả:** Nguyễn Quang Minh ([@nqming](https://github.com/nqming))
- **Đề tài nghiên cứu:** *Bài toán số 15 — Phát triển du lịch thông minh và kinh tế đêm tại Hà Nội*

