# PythonAnywhere 部署步骤

## 准备工作

1. 注册 GitHub 账号（如果有就跳过）
2. 注册 PythonAnywhere 账号 https://www.pythonanywhere.com （选 Free 即可）

## 第一步：推送到 GitHub

```bash
cd /Users/tyousann/code/codex_projects/2024级成绩可视化
git init
git add .
git commit -m "first commit"
```

然后去 https://github.com/new 新建一个仓库（不要勾选 README），复制仓库地址，执行：

```bash
git remote add origin https://github.com/你的用户名/仓库名.git
git branch -M main
git push -u origin main
```

## 第二步：在 PythonAnywhere 上部署

1. 打开 https://www.pythonanywhere.com 并登录
2. 打开 Dashboard → **Consoles** → **Bash**
3. 克隆仓库：
   ```bash
   git clone https://github.com/你的用户名/仓库名.git
   cd 仓库名
   ```
4. 创建虚拟环境并安装依赖：
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install django openpyxl
   ```
5. 回到 Dashboard → **Web** → **Add a new web app**
   - 选 **Manual configuration**
   - Python 版本选 **3.12**
6. 在 Web 页面找到 **Virtualenv**，输入 `/home/你的用户名/仓库名/venv`，点保存
7. 找到 **Code** → **WSGI configuration file**，点进去，删除所有内容，粘贴下面的配置：

```python
import os
import sys

path = '/home/你的用户名/仓库名'
if path not in sys.path:
    sys.path.append(path)

os.environ['DJANGO_SETTINGS_MODULE'] = 'gradeviz.settings'
os.environ['PYTHON_EGG_CACHE'] = '/tmp'

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```

8. 回到 Web 页面，找到 **Static files**，添加：
   - URL: `/static/` → Directory: `/home/你的用户名/仓库名/static`
   - 这个项目静态文件在 dashboard/static 下面，正确映射需要再配一条：
   - URL: `/static/dashboard/` → Directory: `/home/你的用户名/仓库名/dashboard/static/dashboard/`
9. 打开 console，执行数据库迁移和数据导入：
   ```bash
   cd 仓库名
   source venv/bin/activate
   python manage.py migrate
   python manage.py import_grades
   ```
10. 回到 Web 页面，点 **Reload**
11. 打开 `https://你的用户名.pythonanywhere.com/` 就能看到了

## 注意事项

- 免费版 PythonAnywhere 的域名是 `你的用户名.pythonanywhere.com`
- 数据库文件（db.sqlite3）需要提前上传。你可以把项目根目录的 `db.sqlite3` 复制到 PythonAnywhere 对应目录
- 或者直接运行 `python manage.py import_grades` 重新导入
