param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string] $IndexXml
)

if (-not (Test-Path -LiteralPath $IndexXml -PathType Leaf)) {
    [Console]::Error.WriteLine("Index file not found: {0}" -f $IndexXml)
    exit 1
}

$settings = New-Object System.Xml.XmlReaderSettings
$settings.DtdProcessing = [System.Xml.DtdProcessing]::Ignore
$settings.XmlResolver = $null

$document = New-Object System.Xml.XmlDocument
$document.XmlResolver = $null
$reader = [System.Xml.XmlReader]::Create((Resolve-Path -LiteralPath $IndexXml).Path, $settings)
try {
    $document.Load($reader)
}
finally {
    $reader.Dispose()
}

Write-Output "TITLE`tHYPERLINK`tOPERATION"
foreach ($leaf in $document.SelectNodes("//*[local-name()='leaf']")) {
    $titleNode = $leaf.SelectSingleNode("./*[local-name()='title']")
    $hrefNode = $leaf.SelectSingleNode("@*[local-name()='href']")
    $title = if ($null -ne $titleNode) { ($titleNode.InnerText -replace '\s+', ' ').Trim() } else { "" }
    $hyperlink = if ($null -ne $hrefNode) { $hrefNode.Value } else { "" }
    $operation = $leaf.GetAttribute("operation")

    Write-Output ("{0}`t{1}`t{2}" -f $title, $hyperlink, $operation)
}
