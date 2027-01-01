# 유지보수 도구 레퍼런스

> **범위:** 콘텐츠 감사, MathJax 설정, 썸네일·본문 그림 생성 도구. 사이트 실행은 [Quickstart](../tutorials/quickstart.md) 참고.
> **대상:** 블로그 작성자 · 유지보수자.
> **상태:** 구현 반영 — 기준일 2026-12-27.

모든 명령은 저장소 루트에서 실행합니다. 루트 Python 도구와 `tools/`는 [_config.yml](../../_config.yml)의 `exclude`에 포함되어 배포되지 않습니다.

## 1. 도구 목록

| 도구 | 입력 | 출력·변경 | 의존성 |
|---|---|---|---|
| [enable_math.py](../../enable_math.py) `main()` | `_posts/*.md` | 수식이 있는 글에 `math: true` 추가 | Python 표준 라이브러리 |
| [generate_audit_report.py](../../generate_audit_report.py) `main()` | `_posts/*.md` | stdout 또는 `--output` Markdown | PyYAML |
| [generate_thumbnail.py](../../tools/thumbnails/generate_thumbnail.py) | 글·스타일 상수 | 트러블슈팅 대표 이미지 | matplotlib, Pillow |
| [generate_latex_thumbnail.py](../../tools/thumbnails/generate_latex_thumbnail.py) | 글·스타일 상수 | LaTeX 대표 이미지 | matplotlib, Pillow |
| [generate_eval_thumbnails.py](../../tools/thumbnails/generate_eval_thumbnails.py) | 글·스타일 상수 | FID 글과 numbers-eat-pipelines 글의 대표 이미지 | matplotlib, Pillow |
| [matplotlib_string_axis.py](../../tools/figures/matplotlib_string_axis.py) | 스크립트 안의 가상 수치 | Matplotlib y축 글의 전후 비교 그림 `string-axis.webp` | matplotlib, pandas, Pillow |
| [blog_fig_01_grid_fail.puml](../../tools/figures/plantuml-layout/blog_fig_01_grid_fail.puml) | PlantUML 원본 | PlantUML 글 Figure 1 (2x3 격자) | Java, PlantUML 1.2026.10 |
| [blog_fig_02_wide_fail.puml](../../tools/figures/plantuml-layout/blog_fig_02_wide_fail.puml) | PlantUML 원본 | PlantUML 글 Figure 2 (가로 star) | Java, PlantUML 1.2026.10 |
| [blog_fig_03_vertical_success.puml](../../tools/figures/plantuml-layout/blog_fig_03_vertical_success.puml) | PlantUML 원본 | PlantUML 글 Figure 3 겸 대표 이미지 (세로 stack) | Java, PlantUML 1.2026.10 |
| [badge-row.html](../../tools/figures/badge-row.html) | 파일 안의 인라인 SVG 배지 | Jekyll polishing 글 대표 이미지 `badges-fix.webp` | Chrome 또는 Chromium (headless), Pillow |
| [contamination_repetition.py](../../tools/figures/contamination_repetition.py) | 스크립트 안의 수치 | `assets/img/posts/paper-reviews/contamination-factor.webp` | matplotlib, Pillow |
| [dpm_beta_schedule.py](../../tools/figures/dpm_beta_schedule.py) | 스크립트 안의 수식 | Diffusion 2015 리뷰의 스케줄 비교 그림 겸 대표 이미지 `assets/img/posts/paper-reviews/dpm-beta-schedule.webp` | matplotlib, NumPy, Pillow |
| [unetpp_architecture.py](../../tools/figures/unetpp_architecture.py) | 스크립트 안의 노드·연결 정의 | UNet++ 리뷰의 구조 그림 겸 대표 이미지 `assets/img/posts/paper-reviews/unetpp-arch.webp` | matplotlib, Pillow |
| [eval_leakage_cover.py](../../tools/figures/eval_leakage_cover.py) | 스크립트 안의 수치 | 자가 감사 글의 대표 이미지 `assets/img/posts/eval-leakage/cover.webp` | matplotlib, Pillow |
| [skull_mask_cover.py](../../tools/figures/skull_mask_cover.py) | 스크립트 안의 도형과 문구 | 두개골 마스크 글의 대표 이미지 `assets/img/posts/skull-mask/cover.webp` (도식) | matplotlib, Pillow |
| [hd95_libraries.py](../../tools/figures/hd95_libraries.py) | 스크립트 안의 합성 마스크와 수치 | HD95 라이브러리 비교 글의 대표 이미지와 본문 그림 `assets/img/posts/hd95-medpy-monai/cover.webp`, `hd95-vs-blob-size.webp` | matplotlib, NumPy, Pillow, SciPy |
| [rtsp_gop_clock.py](../../tools/figures/rtsp_gop_clock.py) | 스크립트 안의 합성 RTSP·GOP 타임스탬프 | RTSP 재연결 GOP 시계 드리프트 글의 대표 이미지와 본문 그림 `assets/img/posts/rtsp-reconnect-gop-clock-drift/cover.webp`, `gop-clock-drift.webp` | matplotlib, NumPy, Pillow |
| [version_slice_cover.py](../../tools/figures/version_slice_cover.py) | 스크립트 안의 버전 문자열과 문구 | torchvision 버전 검사 트러블슈팅 글의 대표 이미지 `assets/img/posts/troubleshooting/torchvision-version-slice.webp` | matplotlib, Pillow |

## 2. MathJax 설정

```bash
python enable_math.py --check
python enable_math.py
```

`--check`는 파일을 바꾸지 않고 누락만 보고하며, 누락이 있으면 exit 1을 반환합니다. fenced/inline code의 shell 변수 `$NAME`은 수식으로 판정하지 않습니다. 실제 변경 전에는 작업 트리를 확인하고 실행 후 `git diff`를 검토합니다.

## 3. 콘텐츠 감사

```bash
python generate_audit_report.py
python generate_audit_report.py --output /tmp/blog-audit.md
```

기본 출력은 stdout입니다. 보고서는 front matter, 대표 이미지 경로와 글 유형별 기본 섹션을 점검하는 보조 신호이며 사실 검증을 대체하지 않습니다.

## 4. 썸네일 생성

```bash
python tools/thumbnails/generate_thumbnail.py
python tools/thumbnails/generate_latex_thumbnail.py
python tools/thumbnails/generate_eval_thumbnails.py
```

본문 그림과 일부 대표 이미지의 원본은 `tools/figures/`에 있습니다.

```bash
python tools/figures/matplotlib_string_axis.py
python tools/figures/contamination_repetition.py
python tools/figures/dpm_beta_schedule.py
python tools/figures/unetpp_architecture.py
python tools/figures/eval_leakage_cover.py
python tools/figures/skull_mask_cover.py
python tools/figures/hd95_libraries.py
python tools/figures/rtsp_gop_clock.py
python tools/figures/version_slice_cover.py

# PlantUML 1.2026.10, 내장 Smetana 레이아웃 (Graphviz 불필요)
# jar는 https://github.com/plantuml/plantuml/releases/tag/v1.2026.10 에서 받아 저장소 밖에 둡니다(루트에 두면 사이트 빌드에 복사됩니다).
PLANTUML_JAR="$HOME/Downloads/plantuml-1.2026.10.jar"
java -jar "$PLANTUML_JAR" -tpng -Sdpi=192 \
  -o "$PWD/assets/img/posts/plantuml-layout-optimization" tools/figures/plantuml-layout/*.puml
# 생성된 PNG는 Pillow로 WebP 인코딩(blog_fig_02_wide_fail은 lossless=True, 나머지는 quality=85) 후 원본 PNG를 삭제합니다.

chromium --headless --hide-scrollbars --window-size=1200,630 \
  --screenshot=/tmp/badges-fix.png "file://$PWD/tools/figures/badge-row.html"
python -c "from PIL import Image; Image.open('/tmp/badges-fix.png').convert('RGB').save('assets/img/posts/polishing/badges-fix.webp', format='WEBP', quality=85, method=6)"
rm -f /tmp/badges-fix.png
```

PlantUML 그림의 글자 폭과 배지 캡처의 글꼴은 설치된 글꼴에 따라 달라질 수 있습니다. 위 PlantUML 명령의 `-Sdpi=192`는 글에 표시하는 크기의 두 배로 그립니다.

생성 후 이미지 크기, 텍스트 잘림, 라이선스와 실제 글 참조 여부를 확인합니다. 대형 PNG는 게시 크기로 축소합니다.

## 5. Python 의존성

```bash
python -m pip install matplotlib pandas pillow pyyaml scipy
```

별도 Python lockfile은 없습니다. 재현 가능한 자동화에 편입할 때는 requirements 또는 `pyproject.toml` 도입이 필요합니다. 상태: 미구현(목표).
