# Baidu Netdisk Auto-Save Tool

> A Flask + Vue 3 based Baidu Netdisk auto-save system with multi-user management, scheduled tasks, file filtering, resource search, and WeChat Work notifications.

[简体中文](README.md) | English

## ✨ Features

- 🔄 **Auto-Save**: Automatically save Baidu Netdisk shared files to specified directories
- 📁 **File Filtering**: Regex-based file name filtering and renaming
- 📅 **Date Filter**: Only save files modified after a specified date
- 📦 **Size Filter**: Skip files smaller than a specified size (supports B/KB/MB/GB/TB)
- 🔄 **Auto-Update Date**: Automatically update date filter after each successful save
- 👥 **Multi-User**: Support multiple Baidu Netdisk accounts
- ⏰ **Scheduled Tasks**: Global and per-task scheduling with one-click weekday selection
- 🔍 **Resource Search**: Aggregate search across multiple cloud drives (Baidu, Quark, Tianyi, UC, Xunlei, etc.)
- 📱 **WeChat Work Notifications**: Push messages on save success/failure
- 🎯 **Smart Dedup**: Automatically skip already saved files
- 📊 **Status Monitor**: Real-time task execution status and progress
- 💾 **Storage Monitor**: Monitor disk usage and send alerts when threshold exceeded
- 🎨 **Responsive UI**: Desktop and mobile support

## 🚀 Quick Deployment

### Using Docker Compose (Recommended)

```bash
# 1. Deploy PanSou search engine (optional, for resource search)
docker run -d --name pansou --restart unless-stopped -p 8888:8888 ghcr.io/fish2018/pansou:latest

# 2. Clone the project
git clone https://github.com/happy100-dotcom/baidu-autosave-fixed.git
cd baidu-autosave-fixed

# 3. Configure environment variables
cp .env.example .env
# Edit .env to set SESSION_SECRET and ADMIN_PASSWORD

# 4. Build and start
docker-compose build --no-cache
docker-compose up -d

# 5. Open port
sudo ufw allow 5000/tcp
```

### Access

Open your browser and visit `http://your-server-ip:5000/`

- Username: admin
- Password: The ADMIN_PASSWORD you set in .env

## 📋 Requirements

- Docker 20.10+
- Docker Compose 2.0+
- Memory: 1GB minimum, 2GB+ recommended
- Disk: 5GB minimum

## 🔧 Tech Stack

| Component | Technology |
|-----------|-----------|
| Backend | Flask 2.3 + gevent + baidupcs-py |
| Frontend | Vue 3 + Element Plus + Vite |
| Search | PanSou (Go) |
| Deployment | Docker + Docker Compose |
| Notifications | WeChat Work Bot |

## 📜 License

[GNU Affero General Public License v3.0](LICENSE)

## 🙏 Acknowledgments

- [baidupcs-py](https://github.com/PeterDing/BaiduPCS-Py) - Baidu Netdisk Python SDK
- [PanSou](https://github.com/fish2018/pansou) - Cloud drive resource search engine
- [Element Plus](https://element-plus.org/) - Vue 3 UI component library
- [cloud-save-max](https://github.com/wuanqicll-del/cloud-save-max) - File filtering reference

## ⚠️ Disclaimer

This project is for educational and research purposes only. Do not use it for commercial purposes. Users bear their own risks. The developer is not responsible for any direct or indirect losses caused by using this program.
