# Viết lời dẫn cho MiniMax H3

Nguồn: [bộ quy tắc gốc của MiniMax](https://github.com/MiniMax-AI/MiniMax-H3/tree/main/.claude/skills/h3-prompt-writing), video và tệp prompt Ep4 của kênh NPC học dùng AI, và các lượt thử của dự án.

## Luật chung
1. Viết tiếng Anh. Thoại và chữ trên hình giữ tiếng gốc: `<d>[Vietnamese] Cất cho kỹ nghen con.</d>`.
2. Tả kỹ. Tả sơ sài thì ra video sơ sài. Phần tả chính dài khoảng 350–500 từ.
3. Nêu thứ muốn thấy. H3 vẽ cả thứ bạn chỉ nhắc tới: viết «a young man standing just beside the camera» thì mép người đó lọt vào khung; viết «looks just past the camera lens» thì không.
4. Chốt số lượng: `exactly one person`, `exactly one sword`.
5. Cảnh đầu viết `[Shot 1] A medium shot…`, **không** ghi giờ. Từ cảnh hai: `[Shot 2] At 00:03.500, the camera cuts to…`.
6. Trong một cảnh, ghi mốc giờ cho việc cần đúng lúc: `At 00:02.000 he lifts his right arm`. Ghi nhân quả: `only after the hand stops…`.
7. Máy quay viết thành câu: kiểu + biên độ + tốc độ. `The camera pushes in with small amplitude at slow speed toward the letter.`
8. Người nói có mã `(S1)`, `(S2)`, giữ nguyên suốt video. Tả giọng ở ngoài `<d>`.
9. `overall_soundscape` chỉ tả tiếng nền và tiếng động, không chép lại thoại. `non_diegetic_music` là nhạc chỉ khán giả nghe; không có thì ghi `N/A`.

10. Đầu lời dẫn có thể ghi danh sách tệp, mỗi dòng một tệp: `@Image 1: Mặt Lộc.` API tự chuyển phần này vào chỗ khai báo ảnh (app NTSVideoMaker chèn sẵn).

## Khuôn 3 phần: từ chữ, hoặc từ ảnh khung đầu/cuối
```text
integrated_multimodal_description: [Shot 1] <phong cách>, <cỡ cảnh>, <ai, ở đâu, làm gì>…

overall_soundscape: …

non_diegetic_music: N/A
```
Có ảnh khung đầu/cuối thì API tự thêm câu ghép ảnh ở dòng đầu. Đừng tả lại hai ảnh; tả **đường đi** từ ảnh đầu tới ảnh cuối.

## Khuôn 6 phần: từ ảnh, video, giọng tham chiếu
```text
subject_definitions:
<Subject 1> is the … from <Picture 1>, with <mặt, tóc, quần áo>. Take only the person, leaving out the sheet layout and the grey background.
<Subject 2> is the … from <Picture 2>…
<Video 1> is the camera, blocking and timing reference: the orange figure stands for <Subject 1>…
<Audio 1> is the voice-timbre reference for <Subject 1> (S1).

summary:
[reference generation + audio reference] A 5-second …

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved - …
<Video 1> (camera, blocking and timing structure): fully_preserved - …
<Audio 1>: reference - only its vocal timbre guides the delivery.

detailed_description:
<một hai câu phong cách chung>
[Shot 1] …

overall_soundscape:
…

non_diegetic_music:
N/A
```
- Mỗi ảnh ghi rõ **lấy gì, bỏ gì**.
- Nhép môi theo giọng thu sẵn: ghi `<Audio 1> is the recording of the speech of <Subject 1>…`, phần giữ ghi `fully_copy`, phần tiếng ghi `Use <Audio 1> as the complete copied track…`.

## Mẫu phần tả chính theo kiểu phim
**Người thật đời thường**
```text
Realistic live-action cinematic image, natural skin texture, visible pores and fine wrinkles, soft golden side light from the left, shallow depth of field.
[Shot 1] A medium close-up at eye level, the camera almost still with a very slight handheld breath: <Subject 1> … At 00:00.600 she gives a small nod and says slowly, in a warm old voice with a southern Vietnamese accent: (S1) <d>[Vietnamese] …</d> Her lips and jaw move naturally with every syllable.
```
**Hoạt hình 3D dễ thương**
```text
Polished 3D animated feature style, rounded appealing shapes, soft subsurface skin and fur, bright bounced light, clear readable silhouettes.
[Shot 1] A wide shot … <Subject 1> freezes mid-step, his ears shoot straight up, his eyes widen; a half-second hold; then he slowly turns his head toward the noise.
```
**Hoạt hình 3D Trung Quốc**
```text
High-end Chinese 3D animated fantasy series style, realistic-proportioned CG characters with smooth porcelain skin, long flowing hair and layered silk robes simulated strand by strand, volumetric mountain mist, jade and gold light.
[Shot 1] A low-angle medium-wide shot … his sleeves and hair lift in the rising wind as …
```
**Hành động, hiệu ứng:** tả hiệu ứng như vật thể thật, đủ 6 lớp
```text
1 lõi      a blinding white-hot core hugging the blade
2 thân     a thick orange body, darker in every fold
3 mép      ragged tongues tearing off, only the tips translucent
4 sinh ra  dark smoke and glowing embers trailing behind
5 ánh sáng the firelight flickers across her face, armour and the wet ground
6 chuyển động  At 00:00.400 it catches near the hilt, creeps toward the tip, and reaches it at 00:02.000
```
Cho hiệu ứng có vòng đời: hiện ra, sống, tắt, cái mới sinh ra.

## Góc máy khác cho clip có sẵn
Dùng khi gửi `source_clip` (`docs/API.md`). `prompt` tả cảnh bằng một hai câu; `camera` tả chỗ đặt máy mới. API tự ghép phần còn lại.
1. Ghi đủ bốn điều: máy **đặt ở đâu**, **nhìn về đâu**, thấy **mặt hay lưng**, **ai bên trái, ai bên phải**.
2. Đừng chỉ viết `reverse angle`, `side view`: H3 chọn cách dễ nhất là lật gương clip gốc hoặc giữ góc cũ.
3. Gửi ảnh nền nhìn từ phía máy mới (`background`), không thì H3 tự nghĩ ra bối cảnh phía đó.
4. Đứng sau lưng thì trái phải đổi chỗ so với clip gốc.

| Góc | Câu mẫu cho `camera` |
|---|---|
| Sau lưng hai người | `behind the two men, at the back of the shop, looking past their backs out of the open shop front to the sunlit street; their faces are turned away from this camera, the heavyset man on the left and the slim man on the right` |
| Cận mặt một người | `a tight close-up of the heavyset man's face, the camera close to him at eye level, his face fills the frame from the first frame to the last, the slim man stays outside this framing, the shop shelves blurred behind him` |
| Góc nghiêng | `the side of the table: the camera stands beside the slim man at the left end of the table, at seated eye level, and shows both men in side profile facing the right edge of the frame, the slim man near the camera and the heavyset man just beyond him` |

## Chuỗi nhiều đoạn, cảnh đánh nhiều góc máy
Rút từ bộ 18 lời dẫn đi kèm video hướng dẫn PrefixStream (kênh AI老腊肉, 16/12/2026; hai phim 30 và 60 giây, mỗi đoạn 5 giây, khuôn 6 phần). Chỉ học cấu trúc, không chép lời dẫn của kênh vào kho này.
1. **Mỗi đoạn 5 giây là một lời dẫn riêng, giờ đếm lại từ 0.** Mọi đoạn gửi cùng ảnh, cùng thứ tự ảnh.
2. **Khối bối cảnh cố định**: một đoạn văn tả nơi chốn, hướng nắng, màu ánh sáng, độ tương phản, kèm luật trái phải (`In shared views keep <Subject 1> on screen left and <Subject 2> on screen right.`). Chép y nguyên vào mọi đoạn của cùng cảnh; chỉ thêm câu khi ánh sáng thật sự đổi (hiệu ứng phát sáng).
3. **Nhịp có mốc giờ** dạng `1.40–3.20 | <cú cắt> <cỡ cảnh, ống kính, độ cao máy, chuyển động máy>. <việc của người>.` Ba đến năm nhịp mỗi 5 giây.
4. **Nhịp đầu của đoạn nối** bắt đầu bằng `Continue…`, `Resume…` hoặc `Finish…`, tả đúng việc cuối của đoạn trước và dài bằng phần chồng (39 khung = 1,62 giây).
5. **Nhịp cuối ghi trạng thái kết thúc**: `End with <Subject 1> kneeling on the left…`. Muốn đoạn sau tiếp mượt thì dừng giữa chừng: `End midway through that expression.`
6. **Gọi tên cú cắt**: `Hard cut`, `Match cut on a footfall`, `Cut on motion`, `Reverse close-up`, `Insert` (cận vật). Tên cú cắt cho model biết kiểu chuyển cảnh.
7. **Phần giữ nhân vật**: `use <Picture 1> alone for identity and wardrobe`, `Show only the performers called for in each shot.` Trạng thái mang qua đoạn ghi ở đây: hiệu ứng chỉ thuộc một người, vật xuyên suốt «là cùng một vật đã thấy từ đầu», vật không được tự hiện ra trong tay.
8. **Khối nhịp độ cuối phần tả**: diễn đúng tốc độ thật, không quay chậm, không đứng hình. H3 hay tự làm chậm cảnh hành động; đây là chỗ duy nhất tác giả dùng câu cấm, và nó nói về thời gian chứ không nhắc tới vật nào (không trái luật 3).
9. **Va chạm dàn dựng**: ghi `staged`, `theatrical`; che chỗ chạm bằng bụi, khói, góc máy qua vai thay vì tả cú đánh trúng. Ít lỗi tay chân, ít bị lọc bạo lực.
10. **Hiệu ứng qua đoạn**: đoạn sau ghi rõ hiệu ứng đã tắt hay còn (`has already disappeared`, `remains subtly luminous`).
11. **Tiếng**: nối nhiều đoạn thì `non_diegetic_music: N/A`, nhạc thêm lúc dựng.
