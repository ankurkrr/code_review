import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import logging
from app.config import EMAIL_SENDER, EMAIL_PASSWORD, EMAIL_RECIPIENTS, SMTP_HOST, SMTP_PORT

logger = logging.getLogger(__name__)

class EmailNotifier:
    def __init__(self):
        self.sender = EMAIL_SENDER
        self.password = EMAIL_PASSWORD
        self.recipients = EMAIL_RECIPIENTS
        self.host = SMTP_HOST
        self.port = SMTP_PORT

        self.is_configured = bool(self.sender and self.password and self.recipients)

    def send_report(self, repo_name: str, scan_results: dict):
        """
        Formats and sends an HTML email report of the scan results.
        """
        if not self.is_configured:
            logger.warning("Email notifications are not properly configured in .env. Skipping email.")
            return

        total_issues = scan_results.get("total_issues", 0)
        risk_index = scan_results.get("severity_score", 0)
        subject = f"Code Review Report: {repo_name} - {total_issues} Issues Found"

        # Generate HTML content
        html_content = f"""
        <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6;">
                <h2 style="color: #2c3e50;">Code Review Report: {repo_name}</h2>
                <p><strong>Timestamp:</strong> {scan_results.get('timestamp')}</p>
                <p><strong>Total Files Scanned:</strong> {scan_results.get('total_files')}</p>
                <p><strong>Total Issues Found:</strong> {total_issues}</p>
                <p><strong>Risk Index:</strong> <span style="background-color: {'#e74c3c' if risk_index > 0.5 else '#f1c40f' if risk_index > 0.1 else '#2ecc71'}; color: white; padding: 2px 6px; border-radius: 4px;">{risk_index:.2f}</span></p>
                <hr>
        """

        issues = scan_results.get("issues", [])
        if issues:
            html_content += "<h3>Found Issues:</h3><ul>"
            for issue in issues:
                severity_color = "red" if issue.get("severity") in ("CRITICAL", "HIGH") else "orange" if issue.get("severity") == "MEDIUM" else "blue"
                err_code = f" - {issue.get('error_code')}" if issue.get("error_code") else ""
                
                html_content += f"""
                    <li style="margin-bottom: 15px;">
                        <strong><span style="color: {severity_color};">[{issue.get("severity")}{err_code}]</span> {issue.get("category")}</strong><br>
                        <em>File:</em> {issue.get("file_path")}:{issue.get("line_number")}<br>
                        <em>Detail:</em> {issue.get("message")}<br>
                """
                
                if issue.get("suggestion"):
                    html_content += f"<em>Suggestion:</em> {issue.get('suggestion')}<br>"
                    
                if issue.get("suggested_code"):
                    html_content += f"""
                        <pre style="background-color: #f8f9fa; padding: 10px; border-radius: 5px; overflow-x: auto; border: 1px solid #e9ecef; margin-top: 5px;"><code>{issue.get('suggested_code').replace('<', '&lt;').replace('>', '&gt;')}</code></pre>
                    """
                    
                html_content += "</li>"
            html_content += "</ul>"
        else:
            html_content += "<p style='color: green;'><strong>No issues found! Great job.</strong></p>"

        html_content += """
            <p style="font-size: 12px; color: #7f8c8d; margin-top: 30px;">
                Automated by Code Review Agent
            </p>
            </body>
        </html>
        """

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = self.sender
        msg["To"] = ", ".join(self.recipients)

        part = MIMEText(html_content, "html")
        msg.attach(part)

        try:
            logger.info(f"Connecting to SMTP server {self.host}:{self.port} to send email...")
            server = smtplib.SMTP(self.host, self.port)
            server.starttls()
            server.login(self.sender, self.password)
            server.sendmail(self.sender, self.recipients, msg.as_string())
            server.quit()
            logger.info(f"Successfully sent review report email to {len(self.recipients)} recipients.")
        except Exception as e:
            logger.error(f"Failed to send email report: {e}")
