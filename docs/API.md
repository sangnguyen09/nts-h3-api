# Các đường gọi

Mọi đường trừ `/v1/health` cần đầu `Authorization: Bearer <khóa>`. Lỗi luôn có dạng `{"error": {"code", "message"}}`, `message` là câu tiếng Việt hiện thẳng cho người dùng được.

## Trình tự
1. `POST /v1/files` từng tệp tham chiếu, giữ lại `id`.
2. `POST /v1/videos`, giữ lại `id`.
3. `GET /v1/videos/{id}` mỗi 2–5 giây tới khi `status` là `succeeded`, `failed` hoặc `cancelled`.
4. `GET` địa chỉ ở `outputs[0]` để tải MP4. Video và tệp gửi lên tự xóa sau 48 giờ.

## `POST /v1/files`
Thân yêu cầu là chính nội dung tệp, không cần khai kiểu. Nhận PNG, JPEG, WebP (40 MB); MP4, MOV (200 MB, dài 2–15 giây); WAV, MP3, M4A, FLAC (40 MB). Gửi lại cùng nội dung thì nhận cùng `id`.

## `POST /v1/videos`
| Trường | Giá trị | Mặc định |
|---|---|---|
| `prompt` | lời dẫn, tối đa 20.000 ký tự | bắt buộc |
| `files` | `[{"id", "role", "note"}]` | `[]` |
| `seconds` | 4–15 | 5 |
| `resolution` | `480p`, `768p`, `1080p` (cạnh ngắn) | `768p` |
| `aspect_ratio` | `16:9`, `9:16`, `4:3`, `3:4`, `1:1`, `21:9` | `16:9` |
| `quality` | `nhanh`, `dep`, `chi_tiet`, `singularity_v3` | `dep` |
| `style` | `nguoi_that`, `hoat_hinh_3d`, `donghua_3d`, `hanh_dong` | không |
| `generate_audio` | `true`, `false` | `true` |
| `seed` | số nguyên; cùng số thì ra cùng video | ngẫu nhiên |
| `loras` | `[{"name", "strength"}]`, tối đa 2, thay LoRA của `style` | theo `style` |
| `client_request_id` | mã của bên gọi; gửi trùng thì nhận lại việc cũ | không |
| `continue_from` | mã một video đã xong trên máy này; video mới nối tiếp liền hình, liền tiếng (xem dưới) | không |
| `overlap_frames` | `22`, `39`, `56`: số khung đè lên video trước khi nối tiếp | `39` |

`role` của tệp:
- `reference`: tham chiếu. Ảnh gọi trong lời dẫn là `<Picture 1>` (hoặc `@Image 1`, `Ảnh 1`), video `<Video 1>`, tiếng `<Audio 1>`, đánh số theo thứ tự gửi trong từng loại. Tối đa 9 ảnh, 3 video, 3 tiếng.
- `first_frame`, `last_frame`: ảnh khung đầu, khung cuối. Không dùng chung với `reference`.
- `drive_audio`: giọng thu sẵn để nhép môi; video ra giữ đúng tiếng này. Luôn là `<Audio>` cuối cùng.

`detail` chỉ dùng cho video tham chiếu: `blocking` (mặc định) lấy góc máy, vị trí, nhịp và thu video còn 480p để chạy nhanh; `full` giữ cỡ gốc khi cần cả chi tiết hình.

`note` là câu tiếng Anh ngắn tả ảnh, chỉ dùng khi lời dẫn chưa viết theo khuôn 6 phần.

Chế độ suy ra từ tệp: không tệp là `t2v`, có khung đầu/cuối là `i2v`, có `reference` là `r2v`.

`quality`: `dep` tự chọn cách chạy theo nội dung (có video khối thì bám khung, chỉ có ảnh thì ưu tiên mặt sạch). `nhanh` để thử ý, nên đi với `480p`: 5 giây mất khoảng 22 giây máy trên RTX 5090 (bảng tốc độ đủ các chế độ ở `README.md`), có video khối khoảng 55–75 giây; có video khối mà để `nhanh` ở cỡ lớn hơn thì khung dễ lệch.
`style` chỉ gắn LoRA ở chế độ `dep`.
`chi_tiet` (chi tiết cao): model trộn PRISM_DMAD_PDMD (Singularity V2 + 10Eros-Max), 8 bước không LoRA, lịch beta «beta57», CRF 12. Da, vải, cảnh 3D chi tiết hơn `dep`, nhưng mặt người thật có thể lệch ảnh mẫu. **Chỉ nhận ảnh tham chiếu**; chữ thuần, ảnh khung đầu/cuối, video khối trả `QUALITY_UNSUPPORTED`. Cần thêm model 20,3 GB (`cai-dat/tai_model.py --nhom chi-tiet`; máy thuê tự tải). 10Eros-Max là bản tinh chỉnh có cả nội dung người lớn: đọc kỹ trước khi giao khách.
`singularity_v3` (tùy chọn, thử nghiệm): model Singularity V3 của DataifyResearch kèm LoRA Turbo Fusion 8 bước, CRF 12, thời gian như `dep` khi chỉ có ảnh tham chiếu. Hiệu ứng có phần mạnh hơn, giữ mặt gần như `dep`, nhưng không nét hơn. Hợp clip ngắn, ít góc máy: ở clip 15 giây nhiều góc máy, nó hay tự thêm góc và có lần vẽ thừa người. **Chỉ nhận ảnh tham chiếu**, như `chi_tiet`. Cần thêm model 21 GB (`cai-dat.ps1 -SingularityV3` hoặc `cai-dat/tai_model.py <thư mục models> --nhom singularity`); máy thuê không tự tải, đặt vào thì nhận lỗi `MODEL_MISSING`.

## Nối tiếp một video (`continue_from`)
Dùng bộ nút ComfyUI-MiniMaxH3-PrefixStream (MIT): chép đuôi latent của video trước vào đầu video mới, khóa lại bằng mặt nạ tiếng/hình, rồi giải mã cả hai một lần (nút riêng `nts-h3-noi`). Ghép các video nối tiếp liền nhau là ra một cảnh liền, không chỗ nối, không tiếng bụp. Đã thử chuỗi 10 đoạn: giữ mịn tới đoạn cuối.
- `seconds` là phần **mới**: video trả đúng `seconds` giây, bắt đầu ngay sau khung cuối của video trước.
- Lời dẫn tính giờ từ 0 của cả lượt vẽ, gồm phần đè: viết nhịp đầu `0.00–1.62 | Continue …` (39 khung = 1,62 giây; 22 khung = 0,92 giây) tả đúng việc cuối video trước. Cấu trúc ở `docs/VIET-PROMPT-H3.md`, mục «Chuỗi nhiều đoạn».
- Phải cùng tỉ lệ khung và độ phân giải với video trước. Chưa nhận ảnh khung đầu/cuối hay giọng nhép môi. Gửi lại ảnh tham chiếu như đoạn trước.
- Chế độ Đẹp chưa vẽ hai chặng (SelfLift) khi nối tiếp: lượt nối vẽ một chặng ở cỡ đích, có cảnh báo trong `warnings`. Video nối luôn giải mã bằng bộ gốc.
- H3 vẽ tối đa 362 khung một lượt, nên mỗi lượt nối với 39 khung đè tối đa 13 giây.
- Video gốc được nối tiếp phải còn trên máy (`giu_gio`). Máy thuê xóa hết khi tự tắt, nên chuỗi phải làm xong trong một lần bật.
- Trạng thái việc có thêm `continue_from`, `overlap_frames`, `continuable` (video này đã lưu phần để nối tiếp). `GET /v1/capabilities` có `continuation: {"ready", "overlap_frames", "max_frames"}`.

## Khóa ComfyUI
ComfyUI chạy kèm bị khóa bằng mã bí mật mỗi lần bật (đầu `X-NTS-Comfy`, nút `nts-h3-noi`): chương trình hay trang web khác trên máy gọi thẳng ComfyUI bị trả 403, chỉ API điều khiển được nó.

## Trạng thái một việc
`status`: `queued` → `running` → `succeeded` | `failed` | `cancelled`. Kèm `progress` (0–100), `stage` (giai đoạn khi đang chạy, xem `job` ở `/v1/health`), `eta_seconds`, `queue_position`, `outputs`, `error`, `warnings`, `seed`, `width`, `height`, `machine_seconds`.
`DELETE /v1/videos/{id}` hủy việc, kể cả đang chạy (dừng sau bước đang tính).
Một việc chạy quá `toi_da_phut` phút (mặc định 60, tính từ lúc ComfyUI nhận việc) thì bị dừng với lỗi `TIMEOUT`.

## Tắt máy
`POST /v1/shutdown` với `{"force": false}`: tắt API và ComfyUI. Còn video đang chạy hay đang chờ thì trả lỗi `BUSY` (409); `{"force": true}` thì hủy video đang chạy, video đang chờ làm tiếp ở lần bật sau.
Không có việc trong `tra_card_phut` phút (mặc định 10) thì riêng ComfyUI tự tắt để trả card; API vẫn nghe, việc kế chậm thêm khoảng 30 giây.

## `GET /v1/capabilities`
Có thêm `decoders`: `{"dep": …, "nhanh": …}`, tên tệp bộ giải mã hình của từng chế độ. Đẹp dùng bộ gốc (nét hơn), Nhanh dùng Sol (nhanh hơn; card dưới 30 GB thì bộ gốc). Mục `giai_ma` = `sol` / `goc` ép cả hai chế độ.

Chế độ `dep` lưu MP4 ở CRF 12 (ít nén, tệp lớn hơn khoảng 2 lần); `nhanh` giữ CRF 18 của ComfyUI.

## `GET /v1/health`
Không cần khóa. `{"ok", "name", "version", "engine_running", "busy", "warm", "job", "ready", "models", "idle_exit_seconds", "region"}`.
- `ready`: đặt video được chưa (tệp model đã có trên ổ). Máy thuê đang tải model lần đầu thì `false`.
- `warm`: ComfyUI đang chạy và đã làm xong ít nhất một video, tức model đã nằm trong card. `false` thì video kế phải nạp model trước: ở máy nhà thêm khoảng nửa phút, ở máy thuê đọc từ ổ mạng có thể thêm khoảng 25 phút (đo 18/12/2026). Có từ bản 0.2.2.
- `job`: `null`, hoặc `{"stage", "progress", "seconds"}` của video đang làm. `stage`: `starting` (bật ComfyUI), `loading` (nạp model, đọc lời dẫn và ảnh), `sampling` (vẽ, `progress` 5–90), `finishing` (giải mã, ghép, lưu). Không có mã việc hay lời dẫn vì đường này không cần khóa. Có từ bản 0.2.2.
- `models`: `null`, hoặc `{"downloading", "file", "done_bytes", "total_bytes", "error"}` khi máy tự tải model.
- `idle_exit_seconds`: còn bao nhiêu giây rảnh nữa thì API tự tắt hẳn (chỉ máy thuê); `null` khi đang có việc hoặc không tự tắt.
- `region`: vùng RunPod (`RUNPOD_DC_ID`), `null` ở máy nhà.

## Mã lỗi
| Mã | Khi nào |
|---|---|
| `UNAUTHORIZED` | sai hoặc thiếu khóa |
| `INVALID_REQUEST`, `PROMPT_*`, `FILE_*`, `FILES_*`, `TOO_MANY_FILES`, `OPERATION_MISMATCH`, `LORA_UNKNOWN`, `QUALITY_UNSUPPORTED` | yêu cầu sai, chưa tốn giây máy |
| `CONTENT_BLOCKED` (422) | lời dẫn hoặc ghi chú ảnh có chữ thuộc loại máy H3 không làm: cảnh tình dục, khỏa thân, xâm hại trẻ em, tuyên truyền khủng bố, giả mạo người thật (`h3api/chan.py`); câu báo nêu chữ bị chặn; chưa tốn giây máy |
| `IDEMPOTENCY_CONFLICT` | cùng `client_request_id`, khác nội dung |
| `CONTINUE_SOURCE_NOT_FOUND` (404), `CONTINUE_SOURCE_NOT_READY`, `CONTINUE_MISMATCH` (409), `CONTINUE_TOO_LONG` | nối tiếp: không có video trước, video trước chưa xong hoặc làm từ bản cũ, khác cỡ, quá dài |
| `BUSY` | xin tắt máy khi còn việc |
| `MODEL_MISSING` | thiếu tệp model |
| `MODELS_DOWNLOADING`, `MODELS_DOWNLOAD_FAILED` | máy thuê đang tải model lần đầu, hoặc tải hỏng (503) |
| `OUT_OF_MEMORY` | card hoặc RAM thiếu bộ nhớ |
| `ENGINE_*`, `OUTPUT_MISMATCH`, `TIMEOUT`, `SERVER_RESTARTED` | hỏng lúc chạy; đặt lại được |
