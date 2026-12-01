# Báo cáo Lab Day 17 — Agent Knowledge Base

**Họ tên:** Ngô Gia Bảo · **MSSV:** 2A202603482 · **Provider / model:** `LLM_PROVIDER=openai` (Gemini API), `MODEL_STRONG=gemini-3.5-flash-lite`, `MODEL_FAST=gemini-3.1-flash-lite`, chỉ dùng BM25

_Trong báo cáo, tên trang được bỏ tiền tố `graph-nexus-`, trừ các trích dẫn nguyên văn._

## 0. Đọc repo (mục 0.1)

1. Các hệ thống dùng chung 25 câu hỏi, generator (`MODEL_STRONG`, `max_tokens=500`, `ANSWER_SYSTEM`) và `judge`; chỉ khác cách tạo `context` (riêng `closed_book` không truy xuất và dùng system prompt khác). Trong `imap`, `parent = usage()` là bộ đếm thread-local của thread gọi; khi worker xong, `_merge(parent, child)` cộng token vào đó, có `_lock` bảo vệ. `run_one` gọi `reset_usage()` để chỉ tính usage của hệ thống, không tính `judge`.

2. Front matter gồm `url`, `title`, `section`, `prev`, `next`, `links`, `symbols`; `slug` lấy từ tên file và `markdown` là thân bài. `next` và `links` được dùng trong `tool_follow_links` và để tạo cạnh `NEXT`, `LINKS_TO`; `symbols` tạo node `Symbol`/`Object` và cạnh `MENTIONS`/`MEMBER_OF`. `prev` không được đọc ở đâu ngoài `crawl.py`.

3. Các loại câu hỏi: `single_hop` (13), `multi_hop` (4), `aggregation` (2), `cross_component` (3), `conflict` (1), `unanswerable` (2). _(Nhận định sau được viết khi đã xem kết quả chạy.)_ Flat RAG dễ gặp khó ở `conflict` (`q11`) do hai phía nêu thông tin trái ngược, và ở các câu cần gom dữ liệu từ nhiều trang (9/23 câu có 2–3 gold page).

## 1. Khám phá corpus

| Section | timeline-js | timeline-react | examples | features | installing | basics | best-practices | integrations | about | graph-nexus | site | Tổng |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Số trang | 24 | 21 | 13 | 12 | 10 | 8 | 7 | 6 | 5 | 3 | 1 | 110 |

Trang dài nhất: `timeline-js-api` (41,246 ký tự) · ngắn nhất: `examples-teammessages` (105 ký tự) · cặp gần trùng (Jaccard shingle 5 từ ≥ 0,5): 16 cặp khác section, 1 cặp cùng section · top symbol (số trang): `Chart.load` (12), `Chart.layout` (10), `Chart.foreground` (8), `Chart.merge` (6), `Chart.expand` (6).

`timeline-js` và `timeline-react` trùng lặp cao (Jaccard tới 0,98 ở `handling-time` và 0,97 ở `time-zones`), dễ khiến chunk trùng chiếm chỗ trong top-k. Ngoài ra, 9/23 câu cần 2–3 gold page, và tài liệu có mâu thuẫn trực tiếp giữa các trang (như `q11` về thư viện xuất PDF).

## 2. Chunking, BM25, flat RAG

Đo top-6 chunk trên cả 23 câu có gold page; bảng đầu lấy câu đầu tiên của mỗi loại. `x/y` là số gold page tìm được trên tổng số gold page.

| Câu hỏi | Gold page | `fixed` | `heading` |
|---|---|---|---|
| q01 (single_hop) | integrations-webgl | 1/1 | 1/1 |
| q06 (multi_hop) | features-self-links, features-graph-centrality | 2/2 | 2/2 |
| q07 (aggregation) | features-graph-centrality | 1/1 | 1/1 |
| q09 (cross_component) | basics-map-mode, basics-combos | 1/2 | 1/2 |
| q11 (conflict) | features-pdf-export, about-security, integrations-third-party-libraries | 2/3 | 3/3 |

| Cả 23 câu | Số chunk | Recall trung bình | Đủ mọi gold page | Context trung bình |
|---|---|---|---|---|
| fixed | 499 | 0.920 | 19/23 | 6,649 ký tự |
| heading | 808 | 0.935 | 20/23 | 3,713 ký tự |

`heading` giảm context trung bình 44%; recall chỉ khác ở `q11` (từ 0.67 lên 1.00). Khi bỏ breadcrumb, recall vẫn là 0.935, nhưng tỉ lệ chunk hạng 1 thuộc gold page giảm từ 91% xuống 83%. Chênh lệch này chỉ đến từ 2/23 câu: `q10` (`3D View > Limitations`) và `q15` (`3D View > The Camera`). `tokenize()` tách `camelCase` (`setMapMode` → `['setmapmode', 'set', 'map', 'mode']`), giúp truy vấn tự nhiên khớp tên hàm.

## 3. Agentic loop

| Câu | Số bước | Chuỗi hành động | Dừng vì |
|---|---|---|---|
| q01 | 1 | answer | đủ bằng chứng |
| Ngoài benchmark: "Which other documentation pages does the PDF Export page link to?" | 2 | follow_links → answer | đủ bằng chứng |
| q24 | 4 | search → search → search → answer | judge chọn `answer` khi chưa đủ |
| q25 | 4 | search → search → open_page → search | hết số bước |

Không câu nào trong 25 câu dùng `follow_links`; trace trên thuộc nhóm 5 câu thử thêm ngoài benchmark (3/5 câu có dùng), code của agent không thay đổi.

Agentic dùng 2.32 lượt gọi/câu, 2,307 token vào / 135 token ra và 0.000889 USD/câu (flat: 1.00 lượt, 1,057 / 68 token, 0.000488 USD), tức thêm 1.32 lượt và chi phí cao hơn 82%. Latency trung vị tăng từ 1.51s lên 7.04s (trung bình từ 2.68s lên 9.13s). `q01` dừng ngay sau 1 bước, còn `q24` cần 5 lượt gọi LLM (8,619 token vào) mới từ chối. Mức chi phí và độ trễ này không tương xứng trên bộ 25 câu vì accuracy chỉ tăng 2 điểm % (96% → 98%, khoảng bootstrap chứa 0).

## 4. Compiled wiki

Wiki có 18 dòng `CONFLICT:`, trong đó 3 dòng nhắc tới PDF (`export.md`, `getting-started.md`, `map-mode.md`). Trích nguyên văn từ `export.md`:

> CONFLICT: PDF export needs no dependency [graph-nexus-features-pdf-export] vs PDF export requires the PDFKit library [graph-nexus-integrations-third-party-libraries].

Kiểm chứng trên trang gốc:

- `features-pdf-export`: _"None. The PDF writer is built into Nexus, so there is nothing extra to install, import or load with a script tag."_
- `integrations-third-party-libraries`: _"PDF export uses PDFKit and can also use SVG-to-PDFKit."_ `about-security` cũng nêu: _"Using PDF chart export requires importing PDFKit and optionally SVG-to-PDFKit as third-party plugins."_

Chỉ 3/110 trang nhắc tới `PDFKit`: `integrations-third-party-libraries`, `about-security` và `installing-upgrading`. Trang cuối chỉ nói về cách cài đặt legacy, nên không dùng làm bằng chứng chính. Các trang bundler chỉ nói chung về _"extra dependencies"_. Dòng `CONFLICT:` ở trên bỏ sót `about-security`.

Trong 5 câu wiki được 0 điểm, nguyên nhân khác nhau theo từng bước (dò bằng từ khoá). `page_notes` chỉ đọc 6.000 ký tự đầu: ở `q09`, mốc này cắt ngang câu về việc đóng combo trong `basics-map-mode`, còn chi tiết mở lại combo nằm sau mốc. Ở `q04` (mặc định cho combo tròn và combo hình chữ nhật) và `q15`, chi tiết nằm trước mốc nhưng không thấy từ bước ghi chú; chưa rõ nguyên nhân. Ngược lại, ở `q03` và `q13`, chi tiết vẫn có trong context nhưng generator vẫn từ chối hoặc trả lời thiếu.

Chi phí index wiki: 132 lượt gọi, 193,446 token vào / 45,237 token ra, 0.1440 USD (chi phí tham khảo).

## 5. Knowledge graph

Graph đầy đủ có 646 node và 2,424 cạnh.

| Loại node / quan hệ | Số lượng | Lớp |
|---|---|---|
| Node: Symbol 266, Page 110, Section 11, Object 11 | 398 | deterministic |
| Node: Option 82, Feature 57, Method 31, Library 23, Value 21, Component 20, Event 11, Mode 3 | 248 | llm |
| Cạnh: MENTIONS 434, LINKS_TO 347, MEMBER_OF 256, IN_SECTION 110, NEXT 95 | 1242 | deterministic |
| Cạnh: CONFIGURED_BY 108, PART_OF 100, REQUIRES 79, DEFAULT_IS 22, ALTERNATIVE_TO 10, INCOMPATIBLE_WITH 7, REPLACED_BY 7, IGNORES 4 | 337 | llm |
| Cạnh: MENTIONED_IN 489, RELATED 356 | 845 | derived |

Trong 339 triple, 0.3% (1) bị loại vì sai ontology và 0.3% (1) vì sai evidence; còn 337 triple, không có trang lỗi JSON. Type lạ được đổi thành `Feature` theo docstring (0 trường hợp). Chi phí index graph: 110 lượt gọi, 147,863 token vào / 26,127 token ra, 0.1097 USD (chi phí tham khảo).

Ba triple hữu ích nhất:

1. `map mode —IGNORES→ view3d` (`features-3d-view`: _"Map mode is always 2D: `view3d` is ignored while a map is shown."_): hữu ích cho câu hỏi về tương tác giữa các chế độ. Triple có trong context của `q08`, `q09`, `q10`, `q15`; cả 4 câu đều được 1.0 điểm, nhưng chưa đủ để chứng minh triple này quyết định điểm số.
2. `Time series charts —INCOMPATIBLE_WITH→ scale wrapping` (`timeline-react-time-series-charts`: _"Note that if scale wrapping is applied, time series charts will be hidden."_): ghi nhận rõ rằng biểu đồ chuỗi thời gian bị ẩn khi dùng scale wrapping.
3. `chart.merge —REQUIRES→ GraphNexus.create` (`basics-loading-data`: _"Make sure that you've created a chart with GraphNexus.create() before calling any of these functions."_): mô hình hoá đúng điều kiện khởi tạo cho các câu hỏi về quy trình/API.

Triple sai lọt qua bộ lọc: `Graph Nexus —PART_OF→ 3D view` (`examples`: _"A data centre of 57 devices from the internet edge down to the servers. Orbit, zoom and switch layouts in 3D."_). Quan hệ bị ngược chiều (`3D view` mới là tính năng của `Graph Nexus`). `evidence_ok` không bắt được vì chỉ kiểm tra chuỗi con/từ vựng của câu trích, không kiểm tra ngữ nghĩa hay chiều quan hệ.

## 6. GraphRAG

Ở `q11`, subgraph có 55 trang và đủ 3/3 gold page. Context của `graph` có 2/3 gold page, gồm `graph-nexus`, `examples`, `features-chart-export`, `installing-using-graph-nexus-with-rollup`, `features-pdf-export`, `integrations-third-party-libraries`. Khi chọn 6 trang theo số fact trích nguồn, `about-security` (1 fact) xếp dưới các trang như `graph-nexus` (9 fact) nên bị loại. Top-6 chunk của `flat` có đủ 3/3: ngoài 3 gold page còn có `basics-architecture`, `graph-nexus`, `features-chart-export`.

| Hub cut-off | q11: node / cạnh | q11: recall | 23 câu: node / cạnh | 23 câu: recall |
|---|---|---|---|---|
| có (bậc > 40) | 155 / 354 | 0.67 | 190 / 504 | 0.754 |
| không | 239 / 602 | 0.67 | 349 / 939 | 0.732 |

Khi bỏ hub cut-off, subgraph lớn hơn nhiều, nhưng các trang trong context, câu trả lời và điểm judge (0.5) của `q11` không đổi. Recall trung bình giảm chỉ do `q14` (từ 0.50 xuống 0.00), có thể vì các node bậc cao kéo thêm trang chung chung vào context.

## 7. Benchmark

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 36% | 0% | 2.17 | 1.0 | 41 / 85 | 0.0002 | 0 |
| flat | 96% | 93% | 2.68 | 1.0 | 1057 / 68 | 0.0005 | 0 |
| agentic | 98% | 92% | 9.13 | 2.3 | 2307 / 135 | 0.0009 | 0 |
| wiki | 72% | 100% | 4.42 | 1.0 | 2425 / 51 | 0.0009 | 0 |
| graph | 76% | 75% | 3.96 | 1.0 | 2627 / 49 | 0.0009 | 0 |
| hybrid | 88% | 98% | 4.28 | 1.0 | 2849 / 57 | 0.0010 | 0 |

| type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|
| aggregation (n=2) | 50% | 75% | 100% | 75% | 50% | 50% |
| conflict (n=1) | 0% | 50% | 50% | 100% | 50% | 50% |
| cross_component (n=3) | 17% | 100% | 100% | 67% | 67% | 100% |
| multi_hop (n=4) | 38% | 100% | 100% | 88% | 50% | 75% |
| single_hop (n=13) | 38% | 100% | 100% | 62% | 88% | 96% |
| unanswerable (n=2) | 50% | 100% | 100% | 100% | 100% | 100% |

1. **Theo loại câu:** `flat` và `agentic` đều đạt 100% ở `single_hop`, `multi_hop`, `cross_component` và `unanswerable`. Ở `q09`, `q10`, `q18`, recall chỉ là 0.50 nhưng trang `flat` tìm được đã chứa đủ ý chính. `agentic` chỉ hơn `flat` ở `q07` (`aggregation`), nhờ `open_page` lấy thêm thông tin về hướng của betweenness (`directed:true`). `wiki` thắng ở `conflict` (`q11`, chỉ có 1 câu nên chưa thể khái quát) nhưng thua `flat` ở 9 câu khác. `graph` thua `flat` ở 6 câu (`q07`, `q13`, `q14`, `q17`, `q18`, `q19`); 5 câu có recall < 1, trừ `q19`. Đây mới là tương quan, chưa chứng minh nguyên nhân. So với `graph`, `hybrid` trả lời đúng thêm `q13`, `q14`, `q18`, nhưng vẫn được 0 điểm ở `q07` và `q17` dù recall = 1.00; có thể context phức tạp làm generator bỏ sót thông tin.

2. **Recall và accuracy:** cách đo recall khác nhau giữa các hệ thống (`wiki` tính trang được trích nguồn, `graph` chỉ tính trang có đoạn văn), và recall không quyết định hoàn toàn accuracy. `graph` đạt 97% khi recall = 1 (15 câu) nhưng chỉ 31% khi recall < 1 (8 câu). Trong khi đó, `wiki` có recall = 1 ở cả 23 câu nhưng accuracy chỉ 70%; chẳng hạn, `q03` có recall = 1 nhưng được 0 điểm. `hybrid` có recall = 1 ở 22 câu, với accuracy 86%.

3. **Điểm hoà vốn:** N = chi phí index / (chi phí mỗi câu của hệ thống so sánh − chi phí mỗi câu của hệ thống có index); nếu mẫu số ≤ 0 thì không bao giờ hoà vốn. Chi phí mỗi câu (USD): flat 0.000488, agentic 0.000889, wiki 0.000854, graph 0.000910. `wiki` (index 0.1440 USD) không bao giờ hoà vốn so với `flat` và cần 4,138 câu so với `agentic`, với accuracy thấp hơn lần lượt 24 và 26 điểm %. `graph` (index 0.1097 USD) không bao giờ hoà vốn so với cả hai, với accuracy thấp hơn 20 và 22 điểm %.

4. **Kiểm tra tay 5 câu** (chấm độc lập trước khi mở điểm judge): đồng ý với judge 5/5.

| Câu (hệ thống) | q17 (hybrid) | q14 (wiki) | q10 (flat) | q12 (flat) | q06 (agentic) |
|---|---|---|---|---|---|
| Điểm tôi chấm | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Điểm judge | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 |

Dùng cùng `gemini-3.5-flash-lite` cho generator và judge có thể khiến judge ưu ái văn phong của chính model, hoặc cả hai cùng hiểu sai tài liệu.

5. **Khoảng tin cậy 95%** bằng paired bootstrap (1000 lần, seed 17), so với `flat`, đơn vị là điểm %:

| Cặp (A − B) | Chênh lệch | Khoảng 95% | Chứa 0? |
|---|---|---|---|
| flat − closed_book | +60.0 | [+44.0; +74.0] | **không** |
| agentic − flat | +2.0 | [+0.0; +6.0] | có |
| wiki − flat | -24.0 | [-42.0; -8.0] | **không** |
| graph − flat | -20.0 | [-36.0; -6.0] | **không** |
| hybrid − flat | -8.0 | [-18.0; +0.0] | có |

Khoảng chứa 0 nghĩa là chưa đủ bằng chứng kết luận có khác biệt trên cỡ mẫu này.

**Giới hạn:** chỉ có 25 câu và chạy một lần; một số loại chỉ có 1–3 câu. Judge dùng cùng model với generator. Chi phí tính theo giá niêm yết của gói trả phí nên chỉ để tham khảo. Benchmark chạy từ cache và dùng lại latency đã ghi, không tính thời gian chờ do giới hạn tốc độ; một vài lượt gọi chậm (22–44s) làm tăng latency trung bình. Không dùng `llm_seconds` của index để so sánh tốc độ. Bootstrap chưa hiệu chỉnh cho việc so sánh nhiều cặp. `BM25.scores` tính từ lặp lại trong câu hỏi nhiều lần.

**Thay đổi ngoài TODO:** sửa cách lấy slug trên Windows trong `kb/crawl.py`; lưu số liệu lọc triple vào `out/index_costs.json`.

## 8. Khuyến nghị

> _"Với bộ tài liệu SDK thật của công ty, tôi sẽ chọn `flat` RAG với chunking theo `heading` và BM25 làm mặc định vì đạt 96% accuracy, latency trung vị 1.51s và 0.000488 USD/câu mà không tốn chi phí LLM để dựng index như `wiki` (72%) hay `graph` (76%). Tôi không bật `agentic` mặc định vì chỉ hơn `flat` ở `q07` (khoảng bootstrap chứa 0), trong khi latency trung vị tăng lên 7.04s và chi phí mỗi câu cao hơn 82%. Dùng `agentic` cho các câu tổng hợp mới là giả thuyết, cần kiểm chứng trên nhiều câu `aggregation` hơn và trên tài liệu thật."_
