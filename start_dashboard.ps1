$project = "C:\Users\John Tapia\Desktop\ai_stock_agent"
$python  = "C:\Users\John Tapia\AppData\Roaming\uv\python\cpython-3.12.12-windows-x86_64-none\python.exe"
$env:PYTHONPATH = "$project\.venv\Lib\site-packages"

Set-Location $project

Write-Host "==> Regenerating dashboard_v2.html..."
& $python "$project\dashboard_v2.py"

Write-Host "==> Serving on http://localhost:8080 ..."
& $python -m http.server 8080
