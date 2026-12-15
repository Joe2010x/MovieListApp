Agent 定时运行示例
==================

macOS (launchd)
  编辑 com.movielib.agent.plist 里的 python 路径 / 仓库路径 / 环境变量，
  复制到 ~/Library/LaunchAgents/ 后执行：
    launchctl load ~/Library/LaunchAgents/com.movielib.agent.plist

Linux / macOS (cron)
  crontab -e 添加（每 30 分钟处理一次下载目录）：
    */30 * * * * MOVIE_NAS_ROOT=/mnt/movie MOVIE_LIBRARY_ROOT=/mnt/movie \
      MOVIE_INCOMING_DIR=/mnt/movie/incoming \
      /usr/bin/python3 /path/to/MovieApp/tools/run_agent.py watch --once --apply >> /tmp/movielib-agent.log 2>&1

Windows (任务计划程序)
  程序：python.exe
  参数：C:\path\to\MovieApp\tools\run_agent.py watch --once --apply
  起始于：C:\path\to\MovieApp
  触发器：每 30 分钟；在「环境变量」里配置 MOVIE_NAS_ROOT / MOVIE_LIBRARY_ROOT / MOVIE_INCOMING_DIR

说明
  - watch 默认只预演；加 --apply 才会移动/复制/硬链接文件。
  - 首次建议先 dry-run 看报告：tools/run_agent.py watch --once
  - 需要常驻（秒级响应）时直接运行：tools/run_agent.py watch --interval 60 --apply
