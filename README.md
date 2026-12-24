# Tin Quân sự – Phường Đồng Văn (bản web)

Trang tin tự cập nhật, chạy trên GitHub, không cần bật máy tính.

- **Nguồn**: Google News tiếng Việt + 3 nguồn trực tiếp Ninh Bình (Cổng TTĐT phường Đồng Văn, Báo Ninh Bình, Cổng TTĐT tỉnh Ninh Bình) + link bạn tự thêm.
- **Tự cập nhật**: mỗi 3 giờ (8 lần/ngày, giờ Việt Nam).
- **Giao diện**: header có logo + dòng **NEWS - Cập nhật giờ - ngày/tháng/năm**; lưới thẻ — ảnh trên, tiêu đề dưới, khung thông tin bài báo (nguồn, thời gian, nhãn) ở dưới cùng; các tab *Trong Ninh Bình* / *Ngoài Ninh Bình* / *Ưu tiên đăng*, lọc chủ đề, tìm kiếm.
- **Tích chọn ưu tiên đăng**: đăng nhập (tk/mk `admin` / `admin`), tích ô **Ưu tiên** trên thẻ bài — bài chuyển vào tab **Ưu tiên đăng** để thủ trưởng/người viết ưu tiên xử lý. Danh sách được **lưu lên GitHub** (`uu_tien.json`) để đồng bộ giữa các thiết bị.
- **Thêm link**: bấm **＋ Thêm link** trên trang → gửi qua GitHub Issue → tự lên trang.
- **Cập nhật ngay**: bấm **⟳ Cập nhật**, không phải chờ lịch.

Trang live: `https://hoangpp1512.github.io/Tin-QS-DONGVAN/`

## Cấu trúc

```
app_tin.py                       # lấy tin, tạo dist/index.html
LogoPDongVan@4x.png              # logo hiển thị trên header (tự copy vào dist)
uu_tien.json                     # danh sách bài ưu tiên đăng (tự ghi qua GitHub API)
them_link.py                     # đọc link từ Issue, ghi vào links.txt
links.txt                        # danh sách link tự thêm
.github/workflows/main.yml       # lịch cập nhật + deploy
.github/workflows/themlink.yml   # xử lý khi có Issue [Link]
```

## Thiết lập ban đầu (đã có sẵn trên GitHub)

1. Repo **Public**: `hoangpp1512/Tin-QS-DONGVAN`.
2. Workflow: `.github/workflows/main.yml` và `.github/workflows/themlink.yml`.
3. **Settings → Pages → Source: GitHub Actions**.
4. **Actions → Cap nhat tin → Run workflow** (hoặc tự chạy khi push/sửa `app_tin.py`).

## Nguồn trực tiếp Ninh Bình

`app_tin.py` tự lấy bài mới từ 3 trang (đưa vào nhóm **Trong Ninh Bình**):

| Nguồn | Trang | Lấy gì |
|---|---|---|
| Cổng TTĐT phường Đồng Văn | `dongvan.ninhbinh.gov.vn` | 24 bài mới, ảnh `og:image`, ngày đăng |
| Báo Ninh Bình | `baoninhbinh.org.vn` | 80 bài mới, ảnh trong bài, giờ đăng từ URL |
| Cổng TTĐT tỉnh Ninh Bình | `ninhbinh.gov.vn` | 36 bài mới (bỏ mục trong nước – quốc tế), ảnh `og:image`, ngày `DC.Date` |

- Bài từ 3 nguồn này có **ảnh thật** ở đầu thẻ; trùng tiêu đề với Google News thì ưu tiên bản trực tiếp.
- Trang Báo Ninh Bình có cookie challenge, `fetch_page()` tự đọc và gửi lại cookie.
- Hai cổng `*.ninhbinh.gov.vn` chặn IP máy chủ nước ngoài (GitHub Actions). Khi chạy trên Actions, app tự chuyển hướng:
  - cổng tỉnh `ninhbinh.gov.vn`: đọc HTML gốc qua **Jina Reader** (`r.jina.ai`, có làm mới cache), lỗi thì thử proxy Việt Nam;
  - cổng phường và trang bài viết: dùng **proxy HTTP Việt Nam** (lấy danh sách từ ProxyScrape/proxifly, có sẵn danh sách dự phòng), thử song song từng nhóm 4 proxy, ưu tiên proxy vừa thành công;
  - TLS vẫn được xác thực đầu–cuối qua proxy; proxy lỗi/chậm tự bị loại khỏi vòng thử. Nếu một nguồn không lấy được, trang vẫn dựng với các nguồn còn lại.
- Chạy trên máy tại Việt Nam thì app đọc trực tiếp, không cần proxy.
- Riêng tin Google News không kèm ảnh thumbnail trong RSS: thẻ dùng nền đỏ–vàng có tên nguồn thay ảnh; ảnh lỗi cũng tự ẩn về nền này.
- Muốn đổi số bài mỗi nguồn: sửa `limit` trong `dongvan_items()`, `baoninhbinh_items()`, `ninhbinh_items()`.

## Tích chọn ưu tiên đăng

Dành cho thủ trưởng xem tổng quan và chọn bài cần ưu tiên viết/đăng:

1. Bấm **Đăng nhập** ở thanh công cụ → nhập tài khoản `admin`, mật khẩu `admin`. (Đăng nhập chỉ để khóa thao tác tích chọn phía trình duyệt, không phải bảo mật máy chủ.)
2. Trên mỗi thẻ bài có ô **Ưu tiên** ở góc ảnh — tích vào bài cần ưu tiên.
3. Bài được tích có nhãn **Ưu tiên đăng** và tự xuất hiện trong tab **Ưu tiên đăng** (kèm nút *Sao chép danh sách* và *Bỏ chọn tất cả* khi đã đăng nhập).
4. Danh sách ưu tiên được lưu trong trình duyệt (`localStorage`) và **tự ghi lên GitHub** vào file `uu_tien.json` ở nhánh chính, nên máy/trình duyệt khác mở trang sẽ tự tải danh sách mới. Bỏ tích để gỡ khỏi danh sách ưu tiên.
5. Muốn bỏ chọn hàng loạt: vào tab **Ưu tiên đăng** → **Bỏ chọn tất cả**. Bấm **Thoát (admin)** để đăng xuất.

### Đồng bộ lên GitHub

- Để ghi danh sách lên GitHub, bấm **⚙** trên trình duyệt dùng để tích và dán GitHub token (token chỉ lưu trên trình duyệt đó):
  - Fine-grained token: chọn đúng repo, cấp quyền **Contents: Read and write** (bắt buộc để lưu danh sách ưu tiên) và **Actions: Read and write** (nếu muốn bấm **⟳ Cập nhật**).
  - Classic token: cần quyền **repo** + **workflow**.
- Mỗi lần tích/bỏ tích, trang ghi `uu_tien.json` qua GitHub Contents API. Trạng thái hiện cạnh số tin: *Đang lưu lên GitHub…* → *Đã đồng bộ GitHub lúc HH:MM*; nếu lỗi sẽ báo đỏ (kiểm tra token/quyền ở **⚙**).
- Chưa cấu hình token: vẫn tích được nhưng chỉ lưu tạm trên máy đó (báo *Chưa lưu GitHub*), không đồng bộ sang thiết bị khác.
- Nút **↻ Đồng bộ** trong tab **Ưu tiên đăng** tải ngay danh sách mới nhất từ GitHub. Trang cũng tự đồng bộ khi quay lại tab hoặc mỗi 60 giây.
- Khi hai thiết bị cùng sửa, danh sách được gộp theo từng bài; bài đã bỏ có đánh dấu `removed` để máy cũ không tự thêm lại.
- Cấu trúc `uu_tien.json`: `picks` (bài đang ưu tiên, kèm tiêu đề/nguồn/ảnh để vẫn hiện khi bài rời trang) và `removed` (mốc thời gian các bài đã bỏ).

## Thêm link báo

1. Trên trang, bấm **＋ Thêm link**.
2. Dán link, có thể nhập tiêu đề và chọn nhóm.
3. Bấm **Gửi** → GitHub mở trang tạo Issue (đã điền sẵn) → bấm **Create**.
4. Workflow tự thêm vào `links.txt`, dựng lại trang và đóng Issue.
   Khoảng 1–2 phút sau link xuất hiện ở đầu danh sách với nhãn **Tự thêm**.

Chỉ tài khoản **chủ repo / cộng tác viên** mới được chấp nhận, tránh người lạ spam.
Nếu chưa thấy mục Issues: **Settings → General → Features → Issues** bật lại.

Có thể thêm trực tiếp bằng cách sửa `links.txt` trên GitHub:

```
https://baoninhbinh.org.vn/bai-viet.html | Tiêu đề bài | local
```

## Cấu hình GitHub token (⚙)

Dùng cho cả **Cập nhật ngay** và **lưu danh sách Ưu tiên đăng lên GitHub**:

1. Vào **github.com/settings/personal-access-tokens/new**.
2. Repository access: **Only select repositories** → chọn repo tin.
3. Permissions → **Contents: Read and write** (lưu danh sách ưu tiên) và **Actions: Read and write** (cập nhật ngay).
4. Tạo token, copy.
5. Trên trang tin bấm **⚙** → dán token → **Lưu**. Nếu đang có bài ưu tiên chưa lưu GitHub, trang sẽ tự đẩy lên ngay.
6. Từ đó bấm **⟳ Cập nhật** là trang tự dựng lại và tải lại sau 1–2 phút.

Token chỉ nằm trong `localStorage` của trình duyệt đó, không nằm trong code.
Nếu chưa lưu token, nút sẽ mở thẳng trang Actions để bấm **Run workflow**.

## Đổi giờ cập nhật

Sửa trong `.github/workflows/main.yml`:

```yaml
- cron: "0 */3 * * *"     # 8 lần/ngày, mỗi 3 giờ
```

- `0 */6 * * *` → 4 lần/ngày.
- `0 1,13 * * *` → 08:00 và 20:00 giờ Việt Nam.

GitHub có thể chạy trễ 5–20 phút.

## Chạy thử trên máy

```powershell
$env:TIN_OUT_DIR="dist"
$env:TIN_NO_NOTIFY="1"
python app_tin.py
```

Mở `dist/index.html`.

## Lỗi thường gặp khi bấm ⟳

| Hiện tượng | Nguyên nhân | Cách xử lý |
|---|---|---|
| Chỉ mở tab Actions, không tự chạy | Chưa lưu token | Bấm **⚙** → dán token → Lưu |
| `401` | Token sai/hết hạn | Tạo token mới |
| `403` | Token thiếu quyền | Cấp **Actions: Read and write** (và **Contents: Read and write** nếu lưu ưu tiên) |
| `404` | Sai tên repo hoặc token không cấp cho repo đó | Kiểm tra `REPO`, cấp lại quyền |
| `422` | Nhánh mặc định không phải `main` | Bấm **Kiểm tra** ở ⚙ để lấy nhánh đúng |
| Chạy xong nhưng nội dung cũ | Pages CDN giữ bản cũ 5–10 phút | Đợi, hoặc mở link kèm `?t=...` |
| Nút không xuất hiện | Chưa cập nhật `app_tin.py` mới | Upload lại file |

Kiểm tra nhanh: **⚙ → Kiểm tra** sẽ hiện tên repo, nhánh mặc định và trạng thái Pages.
Lưu ý: API trạng thái Pages cần token; nếu chưa lưu token, nó chỉ báo "không đọc được",
không có nghĩa là Pages đang tắt.

## Lưu ý

- Repo **Public**: Actions miễn phí; ai cũng xem được code (không có dữ liệu nhạy cảm).
- Trang chỉ tổng hợp tiêu đề và dẫn link về báo gốc; kiểm tra bản quyền ảnh khi đăng lại.
- Nếu Google tạm chặn IP máy chủ, workflow báo lỗi đỏ; bấm **Re-run**.
- Trên GitHub Actions, app tự lấy thêm 3 nguồn trực tiếp Ninh Bình; trang live tự cập nhật sau khi push.
