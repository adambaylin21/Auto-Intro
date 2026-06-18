# Auto Intro

Template-based image generator: thiết kế một khung ảnh (ảnh nền + text) qua giao diện kéo-thả, rồi tạo hàng loạt ảnh cùng format chỉ khác phần text qua REST API.

## Yêu cầu
- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (khuyên dùng) hoặc pip
- Pillow, FastAPI, Uvicorn, Pydantic v2, python-multipart

## Cài đặt

```bash
# Với uv
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt

# Hoặc với pip thường
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Chạy

```bash
.venv/bin/python main.py
# hoặc
.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
```

Mở trình duyệt tại http://127.0.0.1:8000/

## Cấu trúc

```
.
├── main.py               # FastAPI entry
├── app/
│   ├── models.py         # Pydantic schemas
│   ├── storage.py        # ConfigStore (đọc/ghi config.json)
│   ├── renderer.py       # Pillow rendering
│   └── api.py            # API router
├── web/                  # Frontend thuần (HTML/CSS/JS)
│   ├── index.html        # Danh sách template
│   ├── editor.html       # Editor kéo thả
│   ├── list.js
│   ├── editor.js
│   └── styles.css
├── data/
│   ├── config.json       # Tất cả template (master config)
│   ├── images/           # Ảnh nền do user upload
│   └── fonts/            # TTF (mặc định: DejaVu Sans, Open Sans)
└── output/               # Ảnh đã render
```

## API

Tài liệu đầy đủ có tại `/docs` (Swagger UI).

### Liệt kê / Tạo template

```http
GET /api/templates                              # liệt kê
GET /api/templates/{name}                       # chi tiết
POST /api/templates                             # multipart: image + config
PUT /api/templates/{name}                       # multipart: image (tuỳ chọn) + config
DELETE /api/templates/{name}                    # xoá
GET /api/fonts                                  # liệt kê font có sẵn
```

### Render

```http
POST /api/templates/{name}/render
Content-Type: application/json
{"text": "Xin chào"}
```
→ `{"path":"output/<name>/...png","absolute_path":"/...","url":"/files/..."}`

```http
POST /api/templates/{name}/render-batch
Content-Type: application/json
{"texts": ["A", "B", "C"]}
```
→ `{"paths":[{"path":...,"absolute_path":...,"url":...}, ...]}`

```http
POST /api/templates/{name}/preview              # trả PNG bytes cho UI preview
Content-Type: application/json
{"text": "..."}
```

## Template config

```json
{
  "name": "intro_quote",
  "background_image": "data/images/intro_quote_bg.jpg",
  "canvas": {"width": 1920, "height": 1080},
  "text": {
    "x": 960,
    "y": 540,
    "x_align": "center",      // left | center | right
    "y_align": "middle",      // top | middle | bottom
    "font": "DejaVuSans-Bold",
    "size": 72,
    "color": "#FFFFFF",
    "max_width": 1600,        // 0 = không wrap
    "line_height": 1.2
  }
}
```

`x` / `y` là toạ độ neo trong canvas. Kết hợp `x_align` / `y_align` quyết định neo đó rơi vào điểm nào của bounding-box text (trái/giữa/phải, trên/giữa/dưới).

## Font

Mặc định thư mục `data/fonts/` chứa 8 font hỗ trợ tiếng Việt:

- `DejaVuSans`, `DejaVuSans-Bold`, `DejaVuSans-Italic`, `DejaVuSans-BoldItalic`
- `OpenSans-Regular`, `OpenSans-Bold`, `OpenSans-Italic`, `OpenSans-BoldItalic`

Bạn có thể copy thêm file `.ttf` vào `data/fonts/` rồi chọn trong editor (dropdown sẽ tự cập nhật sau khi reload trang).

## Ví dụ dùng API với curl

```bash
# 1) Tạo template
curl -X POST http://127.0.0.1:8000/api/templates \
  -F "image=@./background.jpg" \
  -F 'config={"name":"quote1","canvas":{"width":1920,"height":1080},"text":{"x":960,"y":540,"x_align":"center","y_align":"middle","font":"DejaVuSans-Bold","size":72,"color":"#FFFFFF","max_width":1600,"line_height":1.2}}'

# 2) Render một text
curl -X POST http://127.0.0.1:8000/api/templates/quote1/render \
  -H "Content-Type: application/json" \
  -d '{"text":"Tiếng Việt có dấu"}'

# 3) Render hàng loạt
curl -X POST http://127.0.0.1:8000/api/templates/quote1/render-batch \
  -H "Content-Type: application/json" \
  -d '{"texts":["Câu 1","Câu 2","Câu 3"]}'
```

## Giới hạn
- Tên template: `^[a-z0-9_]{1,32}$`
- Ảnh nền upload: ≤ 25 MB, định dạng PNG/JPG/WebP/BMP
- Render batch: ≤ 500 text / request
- Canvas tối đa: 8000×8000 px
- Không hỗ trợ emoji màu (Pillow tiêu chuẩn)
- CJK và tiếng Việt có dấu đều OK nếu font được chọn hỗ trợ
