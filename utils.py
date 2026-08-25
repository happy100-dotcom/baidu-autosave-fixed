import os
from loguru import logger

def generate_transfer_notification(tasks_results):
    """generate transfer notification"""
    try:
        content = []
        for task in tasks_results.get("success", []):
            task_name = task.get("name", task.get("url", ""))
            files = tasks_results.get("transferred_files", {}).get(task.get("url", ""), [])
            if files:
                task_name = task_name.replace('《', "").replace('》', "")
                content.append('✅' + " " + task_name + " 转存成功")
                for fp in files:
                    fname = str(fp).replace("\\", "/").rsplit("/", 1)[-1]
                    content.append("  " + '📄' + " " + fname)
                content.append("")
        for task in tasks_results.get("failed", []):
            task_name = task.get("name", task.get("url", ""))
            err = task.get("error", "未知错误")
            content.append('❌' + " " + task_name + " ：" + err)
            content.append("")
        return "\n".join(content)
    except Exception as e:
        logger.error("生成通知内容失败: " + str(e))
        return "生成通知内容失败"

