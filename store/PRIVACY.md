# CPU-GPU — Privacy Notice / プライバシー通知

Last updated: 2026-11-29

## English

CPU-GPU is a local Windows desktop monitor. It does not create an account, connect to a developer-operated cloud service, or send telemetry to the publisher.

When you press **Start**, the app reads CPU, memory, disk, and available NVIDIA GPU 0 readings. It also reads the names, PIDs, memory use, and process start times of running processes to display the process list, evaluate process alert rules, and verify a selected graceful close request. Process details are held for the active monitoring session and are excluded from saved metric history. The app does not read command lines, documents, file contents, prompts, or account credentials.

Monitoring is off until you start it and stops when you press **Stop** or close the app. It does not run a persistent background monitor. GPU values are obtained only from a locally installed `nvidia-smi`; unavailable values remain unavailable rather than being fabricated as zero.

Alert rules are stored locally when you choose **Apply & save**. Metric samples and alert events remain in the current session; CSV export is written only when you explicitly choose an export path. Optional Windows notifications are off by default and can be controlled in the app and Windows notification settings. The app itself sends no notification data to the publisher.

To remove saved rules, remove the app's local settings through Windows or reset its local app data. Exported CSV files are stored where you choose; remove them using Windows File Explorer. Uninstalling the app removes the app package; Windows may retain local app data until it is separately cleared.

For support, use [GitHub Issues](https://github.com/shihuiarenjinba-png/CPU-GPU/issues). Do not post private system information in a public issue.

## 日本語

CPU-GPUはWindows上でローカル動作するモニターです。アカウントを作成せず、開発元が運営するクラウドサービスへ接続せず、計測データを開発元へ送信しません。

ユーザーが**計測開始**を押すと、CPU、メモリ、ディスク、および取得可能なNVIDIA GPU 0の値を読み取ります。プロセス一覧の表示、プロセス条件のアラート、および選択したアプリへの通常終了要求の確認に、実行中プロセスの名前、PID、メモリ使用量、起動時刻も読み取ります。プロセス詳細は監視中のメモリ上で扱い、保存する計測履歴には含めません。コマンドライン、文書、ファイル内容、プロンプト、アカウント認証情報は読み取りません。

監視はユーザーが開始するまで停止しており、**停止**を押すかアプリを閉じると終了します。常時バックグラウンドで監視しません。GPU値はローカルにインストールされた`nvidia-smi`から取得できる場合だけ表示し、取得できない値をゼロに置き換えません。

アラートルールはユーザーが**設定を適用・保存**したときに端末内へ保存します。計測値と通知履歴は現在のセッション内に保持し、CSVはユーザーが保存先を選んで明示的に出力したときだけ作成します。Windows通知は初期状態でオフです。アプリとWindowsの通知設定で制御できます。アプリから開発元へ通知内容を送信しません。

保存したルールは、Windowsからアプリのローカル設定を削除またはリセットして消去できます。CSVは選択した保存先に作成されるため、エクスプローラーから削除してください。アンインストール後もWindowsがローカルデータを保持する場合は、別途削除してください。

サポートは[GitHub Issues](https://github.com/shihuiarenjinba-png/CPU-GPU/issues)から連絡できます。公開Issueに個人情報や非公開のシステム情報を投稿しないでください。
