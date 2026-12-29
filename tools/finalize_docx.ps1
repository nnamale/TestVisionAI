# Обновляет содержание и номера страниц в документе Word. Нужен установленный Microsoft Word.
# Запуск: powershell -ExecutionPolicy Bypass -File tools\finalize_docx.ps1 -Path файл.docx [-Pdf файл.pdf]
param([Parameter(Mandatory)][string]$Path, [string]$Pdf)
$word = New-Object -ComObject Word.Application
# Чужое окно Word с открытыми документами не трогаем
if ($word.Documents.Count -gt 0) { throw "Закройте Word и повторите." }
try {
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $doc = $word.Documents.Open((Resolve-Path $Path).Path, $false, $false)
    foreach ($toc in $doc.TablesOfContents) { 
        $toc.Update()
        $toc.Range.ParagraphFormat.LineSpacingRule = 0      # одинарный интервал: содержание на одной странице
        $toc.Range.ParagraphFormat.SpaceAfter = 4
    }
    $doc.Fields.Update() | Out-Null
    $doc.Save()
    if ($Pdf) { $doc.ExportAsFixedFormat($Pdf, 17) }
    "Pages: " + $doc.ComputeStatistics(2)
    $doc.Close($false)
} finally { $word.Quit() }
