# CH.MLab 설치·실행 가이드 (한국어)

이 문서 하나만 보고 처음부터 끝까지 설치할 수 있게 정리했습니다.
순서대로 따라 하면 됩니다.

![CH.MLab 메인 화면](images/main.png)

---

## 0. 전체 구조 한눈에 보기

CH.MLab은 **ComfyUI 앞에 붙는 웹 UI**입니다.

```
[브라우저: CH.MLab UI]  →  [CH.MLab 서버 (Python)]  →  [ComfyUI + MiniMax H3 모델]
                                   ↓
                              [ffmpeg: 프레임 추출·이어붙이기·리프레임]
```

- 영상 **생성**은 ComfyUI가 GPU로 합니다.
- **마지막 프레임 추출, 이어붙이기, 크롭, 트림**은 CH.MLab이 ffmpeg로 직접 합니다.
  (GPU를 쓰지 않음)
- 사용자는 ComfyUI 화면을 볼 필요가 없습니다.

---

## 1. 시연만 먼저 하고 싶을 때 (GPU·모델 없이)

GPU나 모델 없이 화면부터 둘러보고 싶을 때는 **데모 모드**를 쓰면 됩니다.
진짜 UI가 그대로 뜨고, 생성 결과만 색상 그라디언트 영상으로 대신 나옵니다.

1. Python 3.10 이상 설치 (python.org, 설치 화면에서 **Add python.exe to PATH** 체크)
2. ffmpeg 설치 후 PATH 등록 (아래 2-3 참고)
3. 이 레포 폴더에서 `run_demo.bat` 더블클릭
   (Linux·macOS: `./run_demo.sh`)
4. 브라우저에 http://127.0.0.1:7860 이 열림
   → 오른쪽 위에 `DEMO · no GPU` 표시가 보이면 정상

데모 데이터는 `data_demo/` 폴더에 따로 저장되므로 실제 작업 데이터와 섞이지 않습니다.

---

## 2. 실제로 쓰기 위한 준비물

### 2-1. 하드웨어

| 항목 | 최소 | 권장 |
|---|---|---|
| GPU | NVIDIA 12 GB (RTX 3060 12GB, 4070 등) | 16 GB 이상 (RTX 5060 Ti 16GB 등) |
| 시스템 RAM | 32 GB | 64 GB |
| 디스크 여유 | 50 GB (I2V만) | 80 GB (참조 모드까지) |

> RAM이 16 GB이면 SSD에 **페이지 파일(가상 메모리)을 64 GB 이상** 잡아야 합니다.
> 12 GB 카드는 모델(약 20 GB)의 상당 부분을 RAM으로 내려서 돌리기 때문입니다.
> 찾아본 12 GB 성공 사례는 전부 RAM 32~64 GB였습니다.

Windows 페이지 파일 설정:
설정 → 시스템 → 정보 → 고급 시스템 설정 → 성능 [설정] → 고급 → 가상 메모리 [변경]
→ "자동 관리" 해제 → SSD 드라이브 선택 → 사용자 지정 크기
→ 처음 크기 65536 / 최대 크기 98304 (MB) → 설정 → 재부팅

### 2-2. 소프트웨어

| 항목 | 버전 | 비고 |
|---|---|---|
| ComfyUI | **0.45.0 이상** | H3 노드·이어가기 노드(`MiniMaxH3AddGuide`) 내장 |
| ComfyUI의 PyTorch | **CUDA 13 빌드(cu130)** 권장 | 3060에서 cu128로는 OOM 나던 설정이 cu130에서 돌아갔다는 보고 |
| Python | 3.10 이상 | CH.MLab 서버용 (ComfyUI 내장 Python과 별개로 OK) |
| ffmpeg | 최신 | 이어붙이기·프레임 추출용 |

### 2-3. ffmpeg 설치 (Windows)

1. https://www.gyan.dev/ffmpeg/builds/ 에서 `ffmpeg-release-essentials.zip` 다운로드
2. `C:\ffmpeg` 에 압축 해제 (안에 `bin\ffmpeg.exe` 가 있어야 함)
3. 시작 → "환경 변수" 검색 → 시스템 환경 변수 편집 → 환경 변수 → Path 편집
   → 새로 만들기 → `C:\ffmpeg\bin` → 확인
4. 새 명령 프롬프트에서 `ffmpeg -version` 이 나오면 완료

PATH를 건드리기 싫으면 `config.json` 의 `"ffmpeg"`, `"ffprobe"` 에 전체 경로를 적어도 됩니다.
예: `"ffmpeg": "C:/ffmpeg/bin/ffmpeg.exe"`

---

## 3. ComfyUI 준비

### 3-1. 설치 또는 업데이트

- **ComfyUI portable(Windows)을 새로 받는 경우**:
  https://github.com/Comfy-Org/ComfyUI/releases 에서 최신 portable 다운로드 → 압축 해제
- **이미 쓰고 있는 경우**: `update\update_comfyui.bat` 실행

버전 확인: ComfyUI 실행 창 첫 부분의 `ComfyUI version: 0.xx.x` 가 0.45 이상이어야 합니다.

### 3-2. 커스텀 노드

**필요 없습니다.** CH.MLab은 ComfyUI 기본(코어) 노드만 사용합니다.
설치된 커스텀 노드가 충돌을 일으키면 ComfyUI를 `--disable-all-custom-nodes` 로 실행해 보세요.

---

## 4. 모델 다운로드 — 무엇을, 어디에

모든 파일은 Hugging Face **Comfy-Org/MiniMax-H3** 에 있습니다.
https://huggingface.co/Comfy-Org/MiniMax-H3

### 4-1. 12 GB 이미지→영상(I2V)에 꼭 필요한 5개 (합계 약 42 GB)

| 넣을 폴더 (ComfyUI/models/…) | 파일 | 크기 | 역할 |
|---|---|---|---|
| `diffusion_models/` | `minimax_h3_fl2va_pruned_int8_convrot.safetensors` | 20.97 GB | 본체 모델 (이미지→영상, 텍스트→영상, 처음/끝 프레임) |
| `text_encoders/` | `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` | 15.69 GB | 텍스트 인코더 (프롬프트·이미지 이해) |
| `vae/` | `minimax_h3_video_vae_int8_convrot.safetensors` | 2.81 GB | 영상 VAE (영상 복원) |
| `vae/` | `minimax_h3_audio_vae_fp32.safetensors` | 0.61 GB | 오디오 VAE (소리 생성) — 항상 필요 |
| `loras/` | `minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors` | 1.96 GB | Turbo LoRA (20스텝 → 4스텝, 약 5배 빠름) |

### 4-2. 참조 모드(Reference)까지 쓰려면 추가 2개 (약 23 GB)

| 폴더 | 파일 | 크기 | 역할 |
|---|---|---|---|
| `diffusion_models/` | `minimax_h3_ref2va_pruned_int8_convrot.safetensors` | 20.97 GB | 참조(인물·제품·모션 영상) 기반 생성 모델 |
| `loras/` | `minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors` | 1.96 GB | 참조 모드용 Turbo LoRA |

### 4-3. 왜 이 파일들인가 (다른 버전과 비교)

**본체 모델** (`diffusion_models/`, fl2va와 ref2va 모두 같은 크기 구성)

| 파일 | 크기 | 판단 |
|---|---|---|
| `…_pruned_w6a8` | 15.98 GB | 가장 작음. ComfyUI 0.38 이상 필요. VRAM이 정말 부족할 때 대안 |
| **`…_pruned_int8_convrot`** | 20.97 GB | **기본 선택.** RTX 30/40 계열에서 FP8보다 빠름(30 계열은 FP8 연산 불가) |
| `…_pruned_fp8_scaled` | 20.96 GB | RTX 40/50 계열이면 고려 가능 |
| `…_pruned_bf16` | 40.23 GB | 비양자화. 24 GB 이상용 |
| `…_bf16` (pruned 아님) | 66.28 GB | 전체 원본. 로컬 12~16 GB에는 부적합 |

**텍스트 인코더** (`text_encoders/`)

| 파일 | 크기 | 판단 |
|---|---|---|
| **`qwen3vl_32b_minimax_h3_nvfp4_awq`** | 15.69 GB | **기본 선택.** 가장 작음. RTX 50 계열은 그대로 빠르게 실행, RTX 30/40 계열은 ComfyUI가 자동으로 풀어서 실행(동작은 하지만 조금 느림) |
| `qwen3vl_32b_minimax_h3_int8_convrot` | 27.14 GB | RAM이 64 GB 이상이고 30/40 계열이면 고려 |
| `qwen3vl_32b_minimax_h3_bf16` | 51.51 GB | 원본. 로컬 비추천 |

**영상 VAE** (`vae/`)

| 파일 | 크기 | 판단 |
|---|---|---|
| **`minimax_h3_video_vae_int8_convrot`** | 2.81 GB | **기본 선택.** 디코딩이 약 2배 빠름(ComfyUI 0.36 이상) |
| `minimax_h3_video_vae_fp16` | 5.21 GB | ComfyUI 공식 템플릿 기본값. 문제 생기면 이걸로 교체 |

**Turbo LoRA** (`loras/`)

| 파일 | 판단 |
|---|---|
| **`minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16`** | **기본 선택** (I2V·텍스트·처음/끝 프레임용, 4스텝) |
| `minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16` | 8스텝. 품질 조금 ↑, 속도 ↓ |
| `minimax_h3_fl2v_turbo_4step_v1.3_768p_comfyui_bf16` (lightx2v/Minimax-h3-Turbo) | 더 최신 4스텝 버전(선택). 받으면 Advanced에서 골라 쓰면 됨 |
| **`minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16`** | **참조 모드 기본** |

> 파일 이름에 `comfyui` 가 들어간 버전을 받아야 ComfyUI에서 바로 로드됩니다.
> CH.MLab은 LoRA 이름의 `4step`/`8step` 을 읽어서 스텝 수를 자동으로 맞춥니다.

### 4-4. 자동 다운로드 스크립트 (권장)

손으로 받는 대신 스크립트가 올바른 폴더에 바로 넣어 줍니다. 이미 받은 파일은 건너뜁니다.

```bat
pip install huggingface_hub

rem 받을 목록과 용량만 확인
python tools\download_models.py --comfy "C:\ComfyUI_windows_portable\ComfyUI" --profile i2v-12gb --dry-run

rem I2V 필수 5개 (약 42 GB)
python tools\download_models.py --comfy "C:\ComfyUI_windows_portable\ComfyUI" --profile i2v-12gb

rem 참조 모드까지 7개 (약 65 GB)
python tools\download_models.py --comfy "C:\ComfyUI_windows_portable\ComfyUI" --profile full-12gb
```

| 프로필 | 내용 | 용량 |
|---|---|---|
| `i2v-12gb` | 4-1의 5개 | 42.0 GB |
| `full-12gb` | 4-1 + 4-2 | 65.0 GB |
| `i2v-small` | 본체를 w6a8(16 GB)로 바꾼 I2V 세트 | 37.0 GB |

`--add lora_fl2v_4_v13` 처럼 개별 파일을 더할 수도 있습니다(`--help` 로 목록 확인).

### 4-5. 다 받은 뒤 폴더 모양

```
ComfyUI/
└─ models/
   ├─ diffusion_models/
   │   ├─ minimax_h3_fl2va_pruned_int8_convrot.safetensors
   │   └─ minimax_h3_ref2va_pruned_int8_convrot.safetensors   (참조 모드 쓸 때)
   ├─ text_encoders/
   │   └─ qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors
   ├─ vae/
   │   ├─ minimax_h3_video_vae_int8_convrot.safetensors
   │   └─ minimax_h3_audio_vae_fp32.safetensors
   └─ loras/
       ├─ minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors
       └─ minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors   (참조 모드 쓸 때)
```

---

## 5. 실행

### 5-1. ComfyUI 켜기 (12 GB 카드)

1. 레포의 `comfyui_12gb_launch.bat` 을 **ComfyUI portable 폴더**
   (`run_nvidia_gpu.bat` 이 있는 곳)에 복사
2. 더블클릭
3. 창에 `To see the GUI go to: http://127.0.0.1:8188` 이 뜨면 준비 완료 (이 창은 켜 둔 채로)

이 실행 파일이 하는 일:

| 옵션 | 이유 |
|---|---|
| `--disable-pinned-memory` | RAM이 적은 PC에서 잠긴 메모리 사용을 줄임 |
| `--disable-cuda-malloc` + `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` | 메모리 조각화로 생기는 OOM 방지 |
| `--use-sage-attention` | SageAttention이 설치돼 있으면 속도 ↑. **없으면 이 옵션을 지우세요** (에러남) |

16 GB 이상 카드는 그냥 `run_nvidia_gpu.bat` 으로 켜도 됩니다.
Linux는 ComfyUI 폴더에서 `comfyui_12gb_launch.sh` 를 실행합니다.

### 5-2. CH.MLab 켜기

1. CH.MLab 폴더에서 `run.bat` 더블클릭 (Linux: `./run.sh`)
   - 처음 한 번은 필요한 패키지를 설치하느라 1~2분 걸림
   - `config.json` 이 자동으로 만들어짐
2. 브라우저에 http://127.0.0.1:7860 이 열림
3. 오른쪽 위 상태 표시를 클릭해서 확인:
   - `ComfyUI: connected`
   - `Missing required nodes: none`
   - 팁(Tip)이 뜨면 읽어 볼 것 (PyTorch 버전, 실행 옵션 등)

ComfyUI를 다른 PC에서 돌린다면: 그 PC에서 ComfyUI를 `--listen` 옵션으로 켜고,
CH.MLab의 `config.json` 에서 `"comfy_url": "http://그PC의IP:8188"` 로 바꿉니다.

---

## 6. 처음 테스트하는 순서

12 GB 카드라면 화면의 Quality가 자동으로 **`12 GB · 0.6 MP`** 로 시작합니다. 그대로 두세요.

1. **이미지→영상 5초**
   - Library의 `+ Upload` 로 사진 1장 업로드
   - 카드에 마우스 → `First` 클릭 (First / last frame 모드로 바뀜)
   - 크기가 사진 비율에 맞게 0.6 MP로 자동 조정되는지 확인 (`fitted to image`)
   - 프롬프트 입력 → Length `5.17s` → Generate
   - 예상: 12 GB에서 수 분, 첫 실행은 모델 로딩 때문에 더 걸림
2. **이어 만들기 (Seamless continue)**
   - 결과 카드의 `Continue` → 다음 장면 프롬프트 → Generate
   - 앞 클립의 마지막 1.6초 움직임·소리가 이어지는지 확인
3. **브리지**
   - 하단 타임라인의 두 클립 사이 `⟷` → 연결 장면 프롬프트 → Generate
4. **이어붙이기**
   - 하단 `Join & export` → 이음새마다 smooth / visible change 표시 확인

에러가 나면 History 카드에 ComfyUI의 에러 원문이 그대로 표시됩니다. 그 문장을 캡처해 두세요.

---

## 7. 화면 기능 요약

> **화면 언어:** 상단 오른쪽 언어 선택에서 English / 한국어 / 日本語 / 简体中文 중 고를 수 있어요. 고른 언어는 브라우저에 저장돼서 다음에 열어도 그대로예요. 처음 열면 브라우저 언어를 따라가요.

![이어 만들기](images/continue.png)

- **Library(왼쪽)**: 업로드·생성물 전부. 카드에 마우스를 올리면 `+ Ref`, `First`, `Last`, `Cont.`
  인물·제품은 `Mark as subject` 로 표시해 두면 찾기 쉬움
- **모드**: Reference(참조) / First·last frame(처음·끝 프레임) / Text only(텍스트만)
- **@ 참조**: 프롬프트에 `@` 를 치면 참조 목록이 뜸.
  `@Image1` 같은 표기는 H3 형식(`<Picture 1>`)으로 자동 변환
- **Quality**: Draft 0.4 MP / 12 GB 0.6 MP / Standard 768p / FHD / 직접 입력.
  `⇄` 로 가로↔세로 전환. 길이는 H3 규칙(17k+5 프레임)에 자동으로 맞춤
- **Advanced**: 모델·텍스트 인코더·VAE·LoRA·스텝·샘플러·시드·shift·sparse attention.
  `Download ComfyUI JSON` 으로 실제 보내는 그래프를 받아 ComfyUI에서 열어 볼 수 있음
- **History(오른쪽)**: 진행률, `Continue`, `Use as ref`, `+ Timeline`
- **Timeline(아래)**: 순서 변경, `⟷` 브리지, `Join & export`(같은 포맷이면 무손실)
- **Long video…**: 여러 샷을 적으면 한 구간씩 차례로 생성 → 자동으로 하나의 영상으로 합침

![긴 영상](images/long-video.png)
![타임라인](images/timeline.png)
![Advanced](images/advanced.png)

---

## 8. 문제 해결

| 증상 | 원인 / 해결 |
|---|---|
| 오른쪽 위가 `ComfyUI offline` | ComfyUI 창이 꺼졌거나 주소가 다름. `config.json` 의 `comfy_url` 확인 |
| `Missing required nodes: MiniMaxH3…` | ComfyUI가 0.45보다 낮음 → 업데이트 |
| 모델 드롭다운이 비어 있음 | 파일이 엉뚱한 폴더에 있음 → 4-5 구조 확인 후 ComfyUI 재시작 |
| `CUDA out of memory` | ① Quality를 `12 GB · 0.6 MP` 또는 Draft로 ② Length를 5초로 ③ `comfyui_12gb_launch.bat` 으로 실행 ④ PyTorch cu130 업데이트 |
| PC가 멈춘 듯 느림, 디스크 사용률 100% | RAM 부족으로 스왑 중. 페이지 파일 64 GB 이상, 다른 프로그램 종료 |
| 첫 생성만 유독 오래 걸림 | 정상. 모델(약 40 GB)을 처음 읽는 시간 |
| `Fast generation off · 20 steps` 표시 | Turbo LoRA가 없거나 선택 안 됨 → 4-1의 LoRA 확인 |
| Low VRAM attention 체크가 비활성 | 코어에 없는 선택 노드라 정상. sparse attention이 대신 속도를 올려 줌 |
| `--use-sage-attention` 관련 에러로 ComfyUI가 안 켜짐 | SageAttention 미설치. 실행 파일에서 그 옵션을 지움 |
| Join & export 실패 | ffmpeg가 PATH에 없음 → 2-3 참고 |
| 이어 만들기 버튼이 `Use last frame only` 만 됨 | ComfyUI가 오래돼서 `MiniMaxH3AddGuide` 없음 → 업데이트 |

---

## 9. 라이선스 주의

- CH.MLab: 비상업 이용만 허용, 상업 이용은 별도 허가 (LICENSE 참고)
- MiniMax H3 가중치: MiniMax H3 Community License를 따름.
  적용 지역에서 EU·영국·한국·미국이 제외되어 있고, 매출 기준 이상은 서면 허가가 필요합니다.
  배포·판매 전에 Hugging Face의 최신 LICENSE를 확인하세요.
