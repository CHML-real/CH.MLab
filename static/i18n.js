/* CH.MLab UI language: English / 한국어 / 日本語 / 简体中文.
 *
 * The UI is written in English. In another language every visible text node, placeholder, title
 * and aria-label is swapped for its translation (exact matches, then patterns, then phrase
 * substitutions), and a MutationObserver does the same for anything rendered later.
 * User content (file names, prompts) is marked translate="no" and never touched.
 */
(function () {
  const LANGS = ["en", "ko", "ja", "zh"];
  const IDX = { ko: 0, ja: 1, zh: 2 };

  // English -> [한국어, 日本語, 简体中文]
  const T = {
    // header / status
    "+ Project": ["+ 프로젝트", "+ プロジェクト", "+ 项目"],
    "Project": ["프로젝트", "プロジェクト", "项目"],
    "Project name": ["프로젝트 이름", "プロジェクト名", "项目名称"],
    "Connecting…": ["연결 중…", "接続中…", "连接中…"],
    "ComfyUI offline": ["ComfyUI 꺼짐", "ComfyUI オフライン", "ComfyUI 未连接"],
    "ComfyUI status": ["ComfyUI 상태", "ComfyUI の状態", "ComfyUI 状态"],
    "DEMO · no GPU · clips are placeholders": ["데모 · GPU 없음 · 영상은 임시 화면", "デモ · GPU なし · 動画は仮の映像", "演示 · 无 GPU · 视频为占位画面"],
    "Language": ["언어", "言語", "语言"],
    // library
    "Library": ["라이브러리", "ライブラリ", "素材库"],
    "+ Upload": ["+ 업로드", "+ アップロード", "+ 上传"],
    "Search": ["검색", "検索", "搜索"],
    "Name or prompt…": ["이름이나 프롬프트…", "名前またはプロンプト…", "名称或提示词…"],
    "All": ["전체", "すべて", "全部"],
    "Video": ["영상", "動画", "视频"],
    "Image": ["이미지", "画像", "图片"],
    "Audio": ["오디오", "音声", "音频"],
    "Subjects": ["피사체", "被写体", "主体"],
    "Subject": ["피사체", "被写体", "主体"],
    "All projects": ["모든 프로젝트", "すべてのプロジェクト", "所有项目"],
    "Drag a card into the prompt box, or hover it for quick actions. Drop files here to upload.": [
      "카드를 프롬프트 칸으로 끌어오거나, 마우스를 올려 빠른 버튼을 쓰세요. 파일을 여기로 끌어놓으면 업로드돼요.",
      "カードをプロンプト欄へドラッグするか、カーソルを合わせてクイック操作を使います。ここにファイルをドロップするとアップロードされます。",
      "把卡片拖到提示词框，或悬停使用快捷按钮。将文件拖到这里即可上传。"],
    "Nothing here yet. Upload images, clips or audio, or generate a clip.": [
      "아직 아무것도 없어요. 이미지·영상·오디오를 올리거나 영상을 생성해 보세요.",
      "まだ何もありません。画像・動画・音声をアップロードするか、動画を生成してください。",
      "这里还没有内容。上传图片、视频或音频，或生成一个视频。"],
    "+ Ref": ["+ 참조", "+ 参照", "+ 参考"],
    "First": ["처음", "最初", "首帧"],
    "Last": ["끝", "最後", "尾帧"],
    "Cont.": ["이어", "続き", "续接"],
    "Add as reference": ["참조로 추가", "参照に追加", "添加为参考"],
    "Use as first frame": ["처음 프레임으로 사용", "最初のフレームに使う", "用作首帧"],
    "Use as last frame": ["끝 프레임으로 사용", "最後のフレームに使う", "用作尾帧"],
    "Continue from last frame": ["마지막 프레임에서 이어 만들기", "最後のフレームから続ける", "从最后一帧续接"],
    // preview
    "Preview": ["미리보기", "プレビュー", "预览"],
    "Select a clip or image": ["영상이나 이미지를 선택하세요", "動画か画像を選んでください", "请选择视频或图片"],
    "Continue": ["이어 만들기", "続きを作る", "续接生成"],
    "Lead-in": ["앞 장면 만들기", "前のシーンを作る", "生成前置镜头"],
    "Last frame → library": ["마지막 프레임 → 라이브러리", "最後のフレーム → ライブラリ", "最后一帧 → 素材库"],
    "Frame at playhead": ["현재 위치 프레임 저장", "再生位置のフレームを保存", "保存当前帧"],
    "+ Timeline": ["+ 타임라인", "+ タイムライン", "+ 时间线"],
    "Use as ref": ["참조로 사용", "参照に使う", "用作参考"],
    "Reframe": ["비율 바꾸기", "比率を変更", "更改画幅"],
    "Reframe ratio": ["바꿀 비율", "変更後の比率", "目标画幅"],
    "Reframe method": ["바꾸는 방식", "変更方法", "更改方式"],
    "Blur fill": ["흐림 채우기", "ぼかしで埋める", "模糊填充"],
    "Crop": ["잘라내기", "切り抜き", "裁剪"],
    "Black bars": ["검은 여백", "黒帯", "黑边"],
    "Reuse settings": ["설정 다시 쓰기", "設定を再利用", "复用设置"],
    "Mark as subject": ["피사체로 표시", "被写体に指定", "标记为主体"],
    "Unmark subject": ["피사체 표시 해제", "被写体の指定を解除", "取消主体标记"],
    "Download": ["다운로드", "ダウンロード", "下载"],
    "Delete": ["삭제", "削除", "删除"],
    "Made from this:": ["이걸로 만든 것:", "これから作ったもの:", "由此生成:"],
    "From": ["출처", "元", "来源"],
    "Make a clip that ends exactly where this one starts": [
      "이 영상의 시작에 정확히 이어지는 앞 장면을 만들어요", "この動画の始まりにぴったりつながる前のシーンを作ります", "生成一段正好接到此视频开头的前置镜头"],
    // composer
    "Create": ["만들기", "作成", "创建"],
    "Reference": ["참조", "参照", "参考"],
    "First / last frame": ["처음/끝 프레임", "最初/最後のフレーム", "首帧/尾帧"],
    "Text only": ["텍스트만", "テキストのみ", "仅文本"],
    "Auto-format prompt for H3": ["H3 형식으로 프롬프트 자동 정리", "H3 向けにプロンプトを自動整形", "自动整理为 H3 提示词格式"],
    "Long video…": ["긴 영상…", "長編動画…", "长视频…"],
    "Plan several shots and render them one after another": ["여러 샷을 계획해서 차례로 생성해요", "複数のショットを計画して順番に生成します", "规划多个镜头并依次生成"],
    "First frame": ["처음 프레임", "最初のフレーム", "首帧"],
    "Last frame": ["끝 프레임", "最後のフレーム", "尾帧"],
    "(optional)": ["(선택)", "(任意)", "(可选)"],
    "Drop an image, or use Continue on a clip": ["이미지를 끌어놓거나, 영상에서 이어 만들기를 누르세요", "画像をドロップするか、動画で「続きを作る」を押してください", "拖入图片，或在视频上点击“续接生成”"],
    "Drop an image": ["이미지를 끌어놓으세요", "画像をドロップ", "拖入图片"],
    "Clear": ["비우기", "クリア", "清除"],
    "Continuing a clip · will join the timeline after it": ["영상을 이어 만드는 중 · 결과는 타임라인에서 그 뒤에 붙어요", "動画の続きを作成中 · 結果はタイムラインでその後ろに入ります", "正在续接视频 · 结果会排在时间线中它的后面"],
    "Add references from the Library (+ Ref), or drag cards here. Images keep identity, videos give motion, audio gives sound.": [
      "라이브러리에서 참조를 추가(+ 참조)하거나 카드를 여기로 끌어오세요. 이미지는 생김새, 영상은 움직임, 오디오는 소리를 맡아요.",
      "ライブラリから参照を追加(+ 参照)するか、カードをここへドラッグします。画像は見た目、動画は動き、音声は音を担当します。",
      "从素材库添加参考(+ 参考)，或把卡片拖到这里。图片决定外观，视频提供动作，音频提供声音。"],
    "Prompt — type @ to reference": ["프롬프트 — @를 입력하면 참조를 고를 수 있어요", "プロンプト — @ を入力すると参照を選べます", "提示词 — 输入 @ 可选择参考"],
    "@Image1 turns to camera and smiles, warm morning light…": ["@Image1 이 카메라를 보며 웃는다, 따뜻한 아침 햇살…", "@Image1 がカメラを向いて微笑む、暖かい朝の光…", "@Image1 转向镜头微笑，温暖的晨光…"],
    "subject": ["인물·주체", "人物・主体", "人物/主体"],
    "product": ["제품", "製品", "产品"],
    "style": ["스타일", "スタイル", "风格"],
    "scene": ["장소", "場所", "场景"],
    "motion": ["움직임", "動き", "动作"],
    "camera": ["카메라 움직임", "カメラワーク", "运镜"],
    "sound": ["소리", "音", "声音"],
    "continue": ["이어가기", "続き", "续接"],
    "Quality": ["품질", "画質", "画质"],
    "Draft · 0.4 MP": ["초안 · 0.4 MP", "下書き · 0.4 MP", "草稿 · 0.4 MP"],
    "12 GB · 0.6 MP": ["12GB · 0.6 MP", "12GB · 0.6 MP", "12GB · 0.6 MP"],
    "Standard · 768p": ["표준 · 768p", "標準 · 768p", "标准 · 768p"],
    "FHD · 1080p": ["FHD · 1080p", "FHD · 1080p", "FHD · 1080p"],
    "Custom": ["직접 입력", "カスタム", "自定义"],
    "Ratio": ["비율", "比率", "画幅"],
    "Swap landscape / portrait": ["가로/세로 바꾸기", "横/縦を切り替え", "切换横/竖"],
    "Swap orientation": ["방향 바꾸기", "向きを切り替え", "切换方向"],
    "Width": ["가로", "幅", "宽"],
    "Height": ["세로", "高さ", "高"],
    "Length": ["길이", "長さ", "时长"],
    "Takes": ["생성 개수", "生成数", "生成数量"],
    "Advanced ▾": ["고급 설정 ▾", "詳細設定 ▾", "高级设置 ▾"],
    "Advanced ▴": ["고급 설정 ▴", "詳細設定 ▴", "高级设置 ▴"],
    "Generate": ["생성", "生成", "生成"],
    "Fast generation off · no Turbo LoRA · 20 steps": ["빠른 생성 꺼짐 · Turbo LoRA 없음 · 20스텝", "高速生成オフ · Turbo LoRA なし · 20ステップ", "快速生成关闭 · 无 Turbo LoRA · 20 步"],
    "Models": ["모델", "モデル", "模型"],
    "Diffusion model": ["본체 모델", "拡散モデル", "扩散模型"],
    "Text encoder": ["텍스트 인코더", "テキストエンコーダー", "文本编码器"],
    "Video VAE": ["영상 VAE", "動画 VAE", "视频 VAE"],
    "Audio VAE": ["오디오 VAE", "音声 VAE", "音频 VAE"],
    "Remove LoRA": ["LoRA 빼기", "LoRA を外す", "移除 LoRA"],
    "Strength": ["강도", "強さ", "强度"],
    "No LoRA. Turbo LoRA off → raise steps to ~20.": ["LoRA 없음. Turbo LoRA가 없으면 스텝을 20 정도로 올리세요.", "LoRA なし。Turbo LoRA がない場合はステップを 20 程度に上げてください。", "没有 LoRA。没有 Turbo LoRA 时请把步数调到 20 左右。"],
    "Sampling": ["샘플링", "サンプリング", "采样"],
    "Steps": ["스텝", "ステップ", "步数"],
    "Sampler": ["샘플러", "サンプラー", "采样器"],
    "Scheduler": ["스케줄러", "スケジューラー", "调度器"],
    "Seed": ["시드", "シード", "种子"],
    "-1 = random": ["-1 = 무작위", "-1 = ランダム", "-1 = 随机"],
    "Shift video": ["Shift (영상)", "Shift (動画)", "Shift (视频)"],
    "Shift audio": ["Shift (소리)", "Shift (音声)", "Shift (音频)"],
    "Ref image size": ["참조 이미지 크기", "参照画像サイズ", "参考图尺寸"],
    "6 for 768p, 12 for 1080p (set by size until you edit it)": ["768p는 6, 1080p는 12 (직접 바꾸기 전까지 크기에 맞춰 자동 설정)", "768p は 6、1080p は 12(手動で変えるまでサイズに合わせて自動設定)", "768p 用 6，1080p 用 12(手动修改前按尺寸自动设置)"],
    "Low-VRAM": ["저VRAM", "低VRAM", "低显存"],
    "Low VRAM attention": ["저VRAM 어텐션", "低VRAM アテンション", "低显存注意力"],
    "Head chunks": ["헤드 분할", "ヘッド分割", "头分块"],
    "Chunk feed-forward": ["피드포워드 분할", "フィードフォワード分割", "前馈分块"],
    "Chunks": ["분할 수", "分割数", "分块数"],
    "Seq threshold": ["시퀀스 기준값", "シーケンスしきい値", "序列阈值"],
    "Sparse attention (≈3× faster)": ["Sparse attention (약 3배 빠름)", "Sparse attention (約3倍高速)", "Sparse attention (约快 3 倍)"],
    "Method": ["방식", "方式", "方式"],
    "Keep %": ["유지 %", "保持 %", "保留 %"],
    "Start": ["시작", "開始", "开始"],
    "Download ComfyUI JSON": ["ComfyUI JSON 내려받기", "ComfyUI JSON をダウンロード", "下载 ComfyUI JSON"],
    "Low VRAM attention / chunk feed-forward aren't in this ComfyUI (they came from a PR build). ComfyUI's own offloading still applies; sparse attention below is in core.": [
      "저VRAM 어텐션·피드포워드 분할 노드는 이 ComfyUI에 없어요(PR 빌드 전용). ComfyUI 기본 오프로딩은 그대로 동작하고, 아래 sparse attention은 기본 노드예요.",
      "低VRAM アテンション/フィードフォワード分割はこの ComfyUI にありません(PR ビルド専用)。ComfyUI 標準のオフロードは有効で、下の sparse attention は標準ノードです。",
      "此 ComfyUI 没有低显存注意力/前馈分块节点(仅 PR 版本提供)。ComfyUI 自带的卸载仍然有效，下方的 sparse attention 是内置节点。"],
    // join banner
    "Use last frame only": ["마지막 프레임만 사용", "最後のフレームだけ使う", "只用最后一帧"],
    "Cancel": ["취소", "キャンセル", "取消"],
    // history
    "History": ["기록", "履歴", "历史"],
    "Your generations show up here.": ["생성한 영상이 여기에 쌓여요.", "生成した動画がここに表示されます。", "生成的视频会显示在这里。"],
    "Queued": ["대기 중", "待機中", "排队中"],
    "Generating…": ["생성 중…", "生成中…", "生成中…"],
    "Failed": ["실패", "失敗", "失败"],
    "Cancelled": ["취소됨", "キャンセル済み", "已取消"],
    "Load settings": ["설정 불러오기", "設定を読み込む", "载入设置"],
    "Starting": ["시작하는 중", "開始中", "正在开始"],
    "Running": ["실행 중", "実行中", "运行中"],
    "Saving": ["저장 중", "保存中", "保存中"],
    "Done": ["완료", "完了", "完成"],
    "Done (not verified)": ["완료 (검증 안 됨)", "完了 (未検証)", "完成 (未验证)"],
    "Uploading inputs": ["입력 파일 올리는 중", "入力ファイルをアップロード中", "正在上传输入文件"],
    "Waiting in ComfyUI queue": ["ComfyUI 대기열에서 기다리는 중", "ComfyUI のキューで待機中", "正在 ComfyUI 队列中等待"],
    "Trimming the join": ["이음새 다듬는 중", "つなぎ目を整えています", "正在修整衔接处"],
    "Long video": ["긴 영상", "長編動画", "长视频"],
    "Stop": ["중지", "停止", "停止"],
    "Open film": ["완성 영상 열기", "完成動画を開く", "打开成片"],
    "Resume": ["다시 시작", "再開", "继续"],
    "Paused": ["일시 정지", "一時停止", "已暂停"],
    "Joining segments…": ["구간을 이어붙이는 중…", "区間を結合中…", "正在拼接片段…"],
    // timeline
    "Timeline": ["타임라인", "タイムライン", "时间线"],
    "Crossfade": ["크로스페이드", "クロスフェード", "交叉淡化"],
    "Off (lossless)": ["끔 (무손실)", "オフ (無劣化)", "关闭 (无损)"],
    "Join & export": ["이어붙여 내보내기", "結合して書き出し", "拼接并导出"],
    "+ Continue last clip": ["+ 마지막 영상 이어 만들기", "+ 最後の動画の続きを作る", "+ 续接最后一段"],
    "Move left": ["왼쪽으로", "左へ", "左移"],
    "Move right": ["오른쪽으로", "右へ", "右移"],
    "Remove from timeline": ["타임라인에서 빼기", "タイムラインから外す", "从时间线移除"],
    "Add clips with + Timeline, or Continue a clip to chain shots.": ["+ 타임라인으로 영상을 넣거나, 이어 만들기로 장면을 연결하세요.", "+ タイムラインで動画を追加するか、「続きを作る」でショットをつなげます。", "用 + 时间线 添加视频，或用“续接生成”串联镜头。"],
    // long video dialog
    "+ Shot": ["+ 샷", "+ ショット", "+ 镜头"],
    "Join into one film when done": ["끝나면 하나의 영상으로 이어붙이기", "完了後に1本の動画に結合", "完成后拼接成一部影片"],
    "Close": ["닫기", "閉じる", "关闭"],
    "What happens in this shot…": ["이 샷에서 일어나는 일…", "このショットで起きること…", "这个镜头里发生什么…"],
    "Seconds": ["초", "秒", "秒"],
    "Join": ["연결", "つなぎ", "衔接"],
    "Cut": ["컷", "カット", "切换"],
    // toasts
    "Add a first frame (drop an image or use Continue).": ["처음 프레임을 넣어 주세요 (이미지를 끌어놓거나 이어 만들기 사용).", "最初のフレームを入れてください(画像をドロップするか「続きを作る」)。", "请添加首帧(拖入图片或使用“续接生成”)。"],
    "Add at least one reference.": ["참조를 하나 이상 넣어 주세요.", "参照を1つ以上追加してください。", "请至少添加一个参考。"],
    "Added to timeline": ["타임라인에 추가했어요", "タイムラインに追加しました", "已加入时间线"],
    "Already referenced": ["이미 참조에 있어요", "すでに参照に入っています", "已在参考中"],
    "Bridge: describe how the first clip gets to the second, then Generate.": ["브리지: 첫 영상에서 두 번째 영상으로 어떻게 넘어가는지 쓰고 생성을 누르세요.", "ブリッジ: 1本目から2本目へどうつながるかを書いて「生成」を押してください。", "过渡：描述第一段如何过渡到第二段，然后点击“生成”。"],
    "ComfyUI is offline. Start ComfyUI, then try again.": ["ComfyUI가 꺼져 있어요. ComfyUI를 켠 뒤 다시 시도하세요.", "ComfyUI がオフラインです。ComfyUI を起動してからもう一度お試しください。", "ComfyUI 未运行。请启动 ComfyUI 后重试。"],
    "Continue: describe what happens next, then Generate.": ["이어 만들기: 다음에 일어날 일을 쓰고 생성을 누르세요.", "続き: 次に起きることを書いて「生成」を押してください。", "续接：描述接下来发生的事，然后点击“生成”。"],
    "Every shot needs a prompt.": ["모든 샷에 프롬프트가 필요해요.", "すべてのショットにプロンプトが必要です。", "每个镜头都需要提示词。"],
    "Lead-in: describe what happens before this clip. It will end exactly where the clip starts.": ["앞 장면: 이 영상 전에 일어나는 일을 쓰세요. 이 영상의 시작에 정확히 이어져요.", "前のシーン: この動画の前に起きることを書いてください。動画の始まりにぴったりつながります。", "前置镜头：描述此视频之前发生的事，结尾会正好接上它的开头。"],
    "Long video started. Segments render one after another.": ["긴 영상을 시작했어요. 구간이 하나씩 차례로 생성돼요.", "長編動画を開始しました。区間を1つずつ順に生成します。", "长视频已开始，片段会依次生成。"],
    "No LoRA files found in ComfyUI": ["ComfyUI에 LoRA 파일이 없어요", "ComfyUI に LoRA ファイルがありません", "ComfyUI 中没有 LoRA 文件"],
    "Put at least two clips on the timeline.": ["타임라인에 영상을 두 개 이상 넣어 주세요.", "タイムラインに動画を2本以上入れてください。", "请在时间线上放至少两段视频。"],
    "Seamless continue: describe what happens next. Motion and sound carry over.": ["자연스럽게 이어 만들기: 다음에 일어날 일을 쓰세요. 움직임과 소리가 이어져요.", "シームレスな続き: 次に起きることを書いてください。動きと音が引き継がれます。", "无缝续接：描述接下来发生的事，动作和声音会延续。"],
    "Settings loaded (seed kept — set -1 for a new one).": ["설정을 불러왔어요 (시드 유지 — 새로 하려면 -1).", "設定を読み込みました(シードは維持 — 新しくするには -1)。", "已载入设置(保留种子 — 设为 -1 可换新)。"],
    "This ComfyUI can't load reference videos (LoadVideo missing).": ["이 ComfyUI는 참조 영상을 불러올 수 없어요 (LoadVideo 없음).", "この ComfyUI は参照動画を読み込めません(LoadVideo がありません)。", "此 ComfyUI 无法载入参考视频(缺少 LoadVideo)。"],
    "This ComfyUI's H3 node doesn't take audio references.": ["이 ComfyUI의 H3 노드는 오디오 참조를 받지 않아요.", "この ComfyUI の H3 ノードは音声参照に対応していません。", "此 ComfyUI 的 H3 节点不支持音频参考。"],
    "Write a prompt first.": ["프롬프트를 먼저 써 주세요.", "先にプロンプトを書いてください。", "请先写提示词。"],
    "Exported. All joins look smooth.": ["내보냈어요. 모든 이음새가 자연스러워요.", "書き出しました。すべてのつなぎ目が自然です。", "已导出，所有衔接都很自然。"],
    "Extracting last frame…": ["마지막 프레임 추출 중…", "最後のフレームを抽出中…", "正在提取最后一帧…"],
    "Grabbing frame…": ["프레임 저장 중…", "フレームを保存中…", "正在保存画面…"],
    "Taking the last frame…": ["마지막 프레임 가져오는 중…", "最後のフレームを取得中…", "正在获取最后一帧…"],
    "Joining clips…": ["영상 이어붙이는 중…", "動画を結合中…", "正在拼接视频…"],
    // status dialog
    "System": ["시스템", "システム", "系统"],
    "Missing required nodes:": ["없는 필수 노드:", "不足している必須ノード:", "缺少的必需节点:"],
    "connected": ["연결됨", "接続済み", "已连接"],
    "offline": ["꺼짐", "オフライン", "未连接"],
    "found": ["있음", "あり", "已找到"],
    "none": ["없음", "なし", "无"],
  };

  // whole-text patterns (after trimming): [regex, [ko, ja, zh] builders]
  const P = (re, ko, ja, zh) => [re, [ko, ja, zh]];
  const PATTERNS = [
    P(/^(Video|Image|Audio|Subject) · (.+)$/, (m) => `${T[m[1]][0]} · ${m[2]}`, (m) => `${T[m[1]][1]} · ${m[2]}`, (m) => `${T[m[1]][2]} · ${m[2]}`),
    P(/^Untitled project( \(\d+\))?$/, (m) => `제목 없는 프로젝트${m[1] || ""}`, (m) => `無題のプロジェクト${m[1] || ""}`, (m) => `未命名项目${m[1] || ""}`),
    P(/^Queued (\d+) take\(s\)$/, (m) => `${m[1]}개 생성을 대기열에 넣었어요`, (m) => `${m[1]}件の生成をキューに追加しました`, (m) => `已将 ${m[1]} 个生成加入队列`),
    P(/^(\d+) clips · (.+)$/, (m) => `영상 ${m[1]}개 · ${m[2]}`, (m) => `動画 ${m[1]}本 · ${m[2]}`, (m) => `${m[1]} 段视频 · ${m[2]}`),
    P(/^Fast generation: (\d+) steps$/, (m) => `빠른 생성: ${m[1]}스텝`, (m) => `高速生成: ${m[1]}ステップ`, (m) => `快速生成：${m[1]} 步`),
    P(/^(\d+)s shown$/, (m) => `${m[1]}초`, (m) => `${m[1]}秒`, (m) => `${m[1]} 秒`),
    P(/^Rendering segment (\d+) of (\d+)$/, (m) => `${m[2]}개 중 ${m[1]}번째 구간 생성 중`, (m) => `${m[2]}区間中 ${m[1]}番目を生成中`, (m) => `正在生成第 ${m[1]}/${m[2]} 段`),
    P(/^Done · (\d+) segments$/, (m) => `완료 · 구간 ${m[1]}개`, (m) => `完了 · ${m[1]}区間`, (m) => `完成 · ${m[1]} 段`),
    P(/^Retry segment (\d+)$/, (m) => `${m[1]}번 구간 다시 시도`, (m) => `${m[1]}番目の区間を再試行`, (m) => `重试第 ${m[1]} 段`),
    P(/^(\d+) shots · about (\d+)s(?: · (\d+) continued shot\(s\) capped at 13s)?$/,
      (m) => `샷 ${m[1]}개 · 약 ${m[2]}초` + (m[3] ? ` · 이어가는 샷 ${m[3]}개는 13초로 제한` : ""),
      (m) => `${m[1]}ショット · 約${m[2]}秒` + (m[3] ? ` · 続きのショット${m[3]}本は13秒まで` : ""),
      (m) => `${m[1]} 个镜头 · 约 ${m[2]} 秒` + (m[3] ? ` · ${m[3]} 个续接镜头限 13 秒` : "")),
    P(/^Sampling (\d+)\/(\d+)$/, (m) => `샘플링 ${m[1]}/${m[2]}`, (m) => `サンプリング ${m[1]}/${m[2]}`, (m) => `采样 ${m[1]}/${m[2]}`),
    P(/^Exported\. Visible change at join (.+) — try ⟷ Bridge there\.$/,
      (m) => `내보냈어요. ${m[1]}번 이음새가 튀어요 — 그 자리에 ⟷ 브리지를 써 보세요.`,
      (m) => `書き出しました。つなぎ目 ${m[1]} が目立ちます — そこで ⟷ ブリッジを試してください。`,
      (m) => `已导出。第 ${m[1]} 处衔接有明显跳变 — 可在那里使用 ⟷ 过渡。`),
    P(/^Skipped: (.*)$/, (m) => `건너뜀: ${m[1]}`, (m) => `スキップ: ${m[1]}`, (m) => `已跳过：${m[1]}`),
    P(/^⚠ ([\s\S]*)$/, (m) => "⚠ " + tr(m[1]), (m) => "⚠ " + tr(m[1]), (m) => "⚠ " + tr(m[1])),
    P(/^Tip: ([\s\S]*)$/, (m) => "팁: " + tr(m[1]), (m) => "ヒント: " + tr(m[1]), (m) => "提示：" + tr(m[1])),
    P(/^Not found in ComfyUI: (.*)$/, (m) => "ComfyUI에서 찾지 못함: " + m[1], (m) => "ComfyUI に見つかりません: " + m[1], (m) => "ComfyUI 中未找到：" + m[1]),
    P(/^Uploading (\d+) file\(s\)…$/, (m) => `파일 ${m[1]}개 업로드 중…`, (m) => `${m[1]}件のファイルをアップロード中…`, (m) => `正在上传 ${m[1]} 个文件…`),
    P(/^Reframing to (.+)…$/, (m) => `${m[1]} 비율로 바꾸는 중…`, (m) => `${m[1]} に変更中…`, (m) => `正在改为 ${m[1]}…`),
    P(/^Remove (@\w+)$/, (m) => `${m[1]} 빼기`, (m) => `${m[1]} を外す`, (m) => `移除 ${m[1]}`),
    P(/^Role of (@\w+)$/, (m) => `${m[1]}의 역할`, (m) => `${m[1]} の役割`, (m) => `${m[1]} 的作用`),
    P(/^Shot (\d+) prompt$/, (m) => `${m[1]}번 샷 프롬프트`, (m) => `ショット${m[1]}のプロンプト`, (m) => `镜头 ${m[1]} 提示词`),
    P(/^Remove shot (\d+)$/, (m) => `${m[1]}번 샷 빼기`, (m) => `ショット${m[1]}を外す`, (m) => `移除镜头 ${m[1]}`),
    P(/^Bridge clip (\d+) and (\d+)$/, (m) => `${m[1]}번과 ${m[2]}번 영상 사이 브리지`, (m) => `動画${m[1]}と${m[2]}のブリッジ`, (m) => `第 ${m[1]} 和第 ${m[2]} 段之间的过渡`),
    P(/^(Last export: (smooth|visible change)\. )?Generate a bridge between these clips$/,
      (m) => (m[2] ? `지난 내보내기: ${m[2] === "smooth" ? "자연스러움" : "튐"}. ` : "") + "두 영상 사이를 잇는 브리지 만들기",
      (m) => (m[2] ? `前回の書き出し: ${m[2] === "smooth" ? "自然" : "目立つ"}。` : "") + "2本の動画をつなぐブリッジを作る",
      (m) => (m[2] ? `上次导出：${m[2] === "smooth" ? "自然" : "有跳变"}。` : "") + "生成连接两段视频的过渡"),
    P(/^Delete “(.+)” from the library\? The file is removed too\.$/,
      (m) => `“${m[1]}”을(를) 라이브러리에서 삭제할까요? 파일도 지워져요.`,
      (m) => `「${m[1]}」をライブラリから削除しますか？ファイルも削除されます。`,
      (m) => `要从素材库删除“${m[1]}”吗？文件也会被删除。`),
    // server advice and tips
    P(/^([\d.]+) MP on a 12 GB card: .*$/s,
      (m) => `12GB 카드에서 ${m[1]} MP는 위험해요: 1 MP에서 12GB를 살짝 넘는다는 보고가 있어요. '12GB · 0.6 MP'가 안전하고, 업스케일은 나중에 하세요.`,
      (m) => `12GB カードで ${m[1]} MP は危険です: 1 MP で 12GB をわずかに超えるという報告があります。「12GB · 0.6 MP」が安全で、アップスケールは後で行ってください。`,
      (m) => `12GB 显卡上 ${m[1]} MP 有风险：有报告称 1 MP 峰值略超 12GB。“12GB · 0.6 MP”更安全，之后再放大。`),
    P(/^System RAM is (\d+) GB\. .*$/s,
      (m) => `시스템 RAM이 ${m[1]}GB예요. I2V 파일이 약 42GB이고, 12GB 카드는 20GB 모델의 대부분을 RAM으로 내려서 돌려요. 성공 사례는 RAM 32~64GB였어요. SSD에 페이지 파일을 64GB 이상 잡으세요.`,
      (m) => `システム RAM は ${m[1]}GB です。I2V のファイルは約 42GB で、12GB カードは 20GB のモデルの大半を RAM に退避して動かします。動作例は RAM 32〜64GB でした。SSD に 64GB 以上のページファイルを設定してください。`,
      (m) => `系统内存为 ${m[1]}GB。I2V 文件约 42GB，12GB 显卡会把 20GB 模型的大部分放到内存里运行。成功案例都是 32~64GB 内存。请在 SSD 上设置 64GB 以上的虚拟内存。`),
    P(/^Clips over ~10 s at this size often run out of VRAM on 12 GB\..*$/s,
      () => "이 크기에서 10초가 넘는 영상은 12GB에서 메모리가 자주 부족해요. 짧은 영상을 이어 만들기로 연결하세요.",
      () => "このサイズで10秒を超える動画は 12GB では VRAM 不足になりがちです。短い動画を「続きを作る」でつなげてください。",
      () => "在此尺寸下超过 10 秒的视频在 12GB 上常会显存不足，请用短片段续接。"),
    P(/^1080p on 12 GB was measured with low-VRAM nodes this ComfyUI doesn't have\..*$/s,
      () => "12GB에서 1080p는 이 ComfyUI에 없는 저VRAM 노드로 측정된 값이에요. 표준(768p)에 sparse attention으로 만들고 업스케일하세요.",
      () => "12GB での 1080p は、この ComfyUI にない低VRAM ノードで計測された値です。標準(768p)と sparse attention で作り、後でアップスケールしてください。",
      () => "12GB 上的 1080p 是用此 ComfyUI 没有的低显存节点测得的。请用标准(768p)加 sparse attention 生成，再放大。"),
    P(/^PyTorch is (\S+)\. .*$/s,
      (m) => `PyTorch가 ${m[1]}예요. 12GB 카드에서는 CUDA 13 빌드(cu130)에서 cu128의 메모리 부족 설정이 돌아갔고 더 빨랐다는 보고가 있어요. ComfyUI의 PyTorch를 cu130으로 바꾸는 걸 고려하세요.`,
      (m) => `PyTorch は ${m[1]} です。12GB カードでは CUDA 13 ビルド(cu130)で、cu128 で VRAM 不足だった設定が動き、速くなったという報告があります。cu130 への更新を検討してください。`,
      (m) => `PyTorch 为 ${m[1]}。有报告称在 12GB 显卡上，CUDA 13 版本(cu130)能跑通 cu128 下显存不足的设置，而且更快。建议把 ComfyUI 的 PyTorch 更新为 cu130。`),
    P(/^Out of memory with plenty free\? .*$/s,
      () => "메모리가 남는데도 부족하다고 나오면 comfyui_12gb_launch.bat으로 ComfyUI를 켜세요 (pinned memory·cudaMallocAsync 끄고 expandable_segments 설정).",
      () => "空きがあるのにメモリ不足になる場合は、comfyui_12gb_launch.bat で ComfyUI を起動してください(pinned memory と cudaMallocAsync を無効化、expandable_segments を設定)。",
      () => "明明有空闲却提示显存不足时，请用 comfyui_12gb_launch.bat 启动 ComfyUI(关闭 pinned memory 和 cudaMallocAsync，并设置 expandable_segments)。"),
  ];

  // phrases inside mixed lines (e.g. "1024×576 · 5.2s · seed 123 · generated · verified"): [en, ko, ja, zh]
  const SUBS = [
    [" · fitted to image", " · 이미지에 맞춤", " · 画像に合わせた", " · 已适配图片"],
    ["not verified", "검증 안 됨", "未検証", "未验证"], ["verified", "검증됨", "検証済み", "已验证"],
    ["join trimmed ", "이음새 정리 ", "つなぎ目調整 ", "衔接修整 "], ["seams: ", "이음새: ", "つなぎ目: ", "衔接："],
    ["visible change", "튐", "目立つ", "有跳变"], ["not measured", "측정 안 됨", "未計測", "未测量"], ["smooth", "자연스러움", "自然", "自然"],
    ["seed ", "시드 ", "シード ", "种子 "], [" · generated", " · 생성", " · 生成", " · 生成"], [" · upload", " · 업로드", " · アップロード", " · 上传"],
    [" · edit", " · 편집", " · 編集", " · 编辑"], [" · frame", " · 프레임", " · フレーム", " · 画面"],
    [" · seamless", " · 자연스럽게 이어짐", " · シームレス", " · 无缝续接"], [" · bridge", " · 브리지", " · ブリッジ", " · 过渡"],
    [" · lead-in", " · 앞 장면", " · 前のシーン", " · 前置镜头"], ["segment ", "구간 ", "区間 ", "片段 "],
    [" · Ready", " · 준비됨", " · 準備完了", " · 就绪"], [" · Queue ", " · 대기 ", " · キュー ", " · 队列 "],
    ["can't pin clips, so it cuts instead.", "영상을 고정할 수 없어서 컷으로 바꿨어요.", "動画を固定できないためカットにしました。", "无法固定片段，已改为切换。"],
    ["Shot ", "샷 ", "ショット ", "镜头 "],
  ];

  // blocks whose sentences mix bold words: swapped as a whole
  const HTML = {
    seqHelp: [
      "샷마다 하나의 구간으로 차례로 생성하므로, 12GB 카드에는 한 번에 영상 하나만 올라가요. <b>이어가기</b>는 앞 구간의 끝(움직임과 소리)을 다음 구간으로 넘기고, <b>컷</b>은 새로 시작해요. 지금 모드·참조·크기·모델을 그대로 쓰고, 처음/끝 프레임 모드는 텍스트 모드로 실행돼요.",
      "ショットごとに1区間ずつ順番に生成するので、12GB カードに載るのは常に1本だけです。<b>続き</b>は前の区間の終わり(動きと音)を次へ引き継ぎ、<b>カット</b>は新しく始めます。現在のモード・参照・サイズ・モデルを使い、最初/最後のフレームモードはテキストとして実行します。",
      "每个镜头作为一段依次生成，所以 12GB 显卡上同时只放一段视频。<b>续接</b>会把上一段的结尾(动作和声音)带到下一段，<b>切换</b>则重新开始。沿用当前的模式、参考、尺寸和模型，首帧/尾帧模式会按文本模式运行。"],
  };

  // join banner sentence (built by the app with names): kind + text
  const JOIN = {
    "Bridge": ["브리지", "ブリッジ", "过渡"],
    "Seamless continue": ["자연스럽게 이어 만들기", "シームレスな続き", "无缝续接"],
  };
  JOIN["Lead-in"] = T["Lead-in"];
  const joinText = {
    en: { bridge: (a, b) => `from the end of <b>${a}</b> to the start of <b>${b}</b>`, cont: (a) => `from the end of <b>${a}</b> — its last 1.6 s of motion and sound are carried over`, lead: (b) => `into the start of <b>${b}</b>`, after: "The new clip goes right after it on the timeline.", before: "The new clip goes right before it on the timeline.", sep: ". " },
    ko: { bridge: (a, b) => `<b>${a}</b>의 끝에서 <b>${b}</b>의 시작까지 이어요`, cont: (a) => `<b>${a}</b>의 끝에서 이어요 — 마지막 1.6초의 움직임과 소리가 넘어와요`, lead: (b) => `<b>${b}</b>의 시작으로 이어지는 앞 장면이에요`, after: "새 영상은 타임라인에서 바로 뒤에 들어가요.", before: "새 영상은 타임라인에서 바로 앞에 들어가요.", sep: ". " },
    ja: { bridge: (a, b) => `<b>${a}</b> の終わりから <b>${b}</b> の始まりへつなぎます`, cont: (a) => `<b>${a}</b> の終わりから続けます — 最後の1.6秒の動きと音を引き継ぎます`, lead: (b) => `<b>${b}</b> の始まりにつながる前のシーンです`, after: "新しい動画はタイムラインでそのすぐ後ろに入ります。", before: "新しい動画はタイムラインでそのすぐ前に入ります。", sep: "。" },
    zh: { bridge: (a, b) => `从 <b>${a}</b> 的结尾过渡到 <b>${b}</b> 的开头`, cont: (a) => `从 <b>${a}</b> 的结尾续接 — 延续最后 1.6 秒的动作和声音`, lead: (b) => `接到 <b>${b}</b> 开头的前置镜头`, after: "新视频会排在时间线中它的后面。", before: "新视频会排在时间线中它的前面。", sep: "。" },
  };

  let LANG = localStorage.getItem("chm.lang");
  if (!LANGS.includes(LANG)) {
    const nav = (navigator.language || "").toLowerCase();
    LANG = nav.startsWith("ko") ? "ko" : nav.startsWith("ja") ? "ja" : nav.startsWith("zh") ? "zh" : "en";
  }

  function tr(text) {
    if (LANG === "en" || !text) return text;
    const i = IDX[LANG];
    const m = text.match(/^(\s*)([\s\S]*?)(\s*)$/);
    const core = m[2];
    if (!core) return text;
    if (Object.prototype.hasOwnProperty.call(T, core)) return m[1] + T[core][i] + m[3];
    for (const [re, fns] of PATTERNS) { const r = core.match(re); if (r) return m[1] + fns[i](r) + m[3]; }
    let out = core, hit = false;
    for (const row of SUBS) if (out.includes(row[0])) { out = out.split(row[0]).join(row[1 + i]); hit = true; }
    return hit ? m[1] + out + m[3] : text;
  }

  const SKIP = new Set(["SCRIPT", "STYLE", "TEXTAREA", "CODE", "PRE"]);
  const ATTRS = ["placeholder", "title", "aria-label"];

  function translateNode(n) {
    if (n.nodeType === 3) {
      const p = n.parentElement;
      if (!p || SKIP.has(p.tagName) || p.closest('[translate="no"]')) return;
      if (n.__en === undefined || n.nodeValue !== n.__shown) n.__en = n.nodeValue;  // new text set by the app
      if (p.tagName === "OPTION" && !p.hasAttribute("value")) p.setAttribute("value", n.__en.trim());  // keep the English value
      const v = tr(n.__en);
      if (v !== n.nodeValue) n.nodeValue = v;
      n.__shown = n.nodeValue;
      return;
    }
    if (n.nodeType !== 1 || n.getAttribute("translate") === "no" || ["SCRIPT", "STYLE"].includes(n.tagName)) return;
    n.__enAttr = n.__enAttr || {};
    for (const a of ATTRS) {
      if (!n.hasAttribute(a)) continue;
      const cur = n.getAttribute(a);
      if (n.__enAttr[a] === undefined || cur !== n.__enAttr["_" + a]) n.__enAttr[a] = cur;
      const v = tr(n.__enAttr[a]);
      if (v !== cur) n.setAttribute(a, v);
      n.__enAttr["_" + a] = n.getAttribute(a);
    }
    if (SKIP.has(n.tagName)) return;  // e.g. TEXTAREA: placeholder translated above, its text is the user's
    if (n.hasAttribute("data-i18n-html")) {
      if (n.__enHTML === undefined) n.__enHTML = n.innerHTML;
      const set = HTML[n.getAttribute("data-i18n-html")];
      n.innerHTML = LANG !== "en" && set ? set[IDX[LANG]] : n.__enHTML;
      return;
    }
    for (const c of Array.from(n.childNodes)) translateNode(c);
  }

  function setLang(l) {
    LANG = LANGS.includes(l) ? l : "en";
    localStorage.setItem("chm.lang", LANG);
    document.documentElement.lang = LANG === "zh" ? "zh-CN" : LANG;
    translateNode(document.body);
    window.dispatchEvent(new CustomEvent("chm:lang", { detail: LANG }));
  }

  const obs = new MutationObserver((muts) => {
    for (const m of muts) {
      if (m.type === "childList") m.addedNodes.forEach(translateNode);
      else if (m.type === "attributes") {
        const el = m.target;
        if (el.__enAttr && el.getAttribute(m.attributeName) === el.__enAttr["_" + m.attributeName]) continue;  // our own change
        translateNode(el);
      } else if (m.type === "characterData" && m.target.nodeValue !== m.target.__shown) translateNode(m.target);
    }
  });

  window.CHM_I18N = {
    t: (s) => tr(s),
    setLang,
    get lang() { return LANG; },
    joinKind: (k) => (LANG === "en" ? k : (JOIN[k] || [k, k, k])[IDX[LANG]]),
    join: joinText,
  };
  document.addEventListener("DOMContentLoaded", () => {
    document.documentElement.lang = LANG === "zh" ? "zh-CN" : LANG;
    translateNode(document.body);
    obs.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
    const sel = document.getElementById("langSel");
    if (sel) { sel.value = LANG; sel.addEventListener("change", () => setLang(sel.value)); }
  });
})();
