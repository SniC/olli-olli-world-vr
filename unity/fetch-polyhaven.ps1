# Downloads the CC0 Poly Haven assets the baked lodge uses into Assets/PolyHaven (not committed; the built
# bundle is). Models: FBX at 1K with their textures. Textures: 1K JPG colour, normal (OpenGL) and roughness.
# Usage: pwsh unity/fetch-polyhaven.ps1
$ErrorActionPreference = 'Stop'
$models = @('sofa_02', 'Rockingchair_01', 'CoffeeTable_01', 'ClassicConsole_01', 'wooden_bookshelf_worn',
            'lantern_chandelier_01', 'wooden_candlestick', 'vintage_oil_lamp', 'wicker_basket_01', 'throw_pillows_01',
            'mantel_clock_01', 'hanging_picture_frame_02', 'gamepad', 'wooden_axe_02',
            'sofa_03', 'WoodenTable_01', 'side_table_01', 'modern_wooden_cabinet', 'fancy_picture_frame_01',
            'calathea_orbifolia_01', 'book_encyclopedia_set_01', 'industrial_wall_sconce', 'ceramic_vase_01',
            'wooden_crate_02', 'spray_paint_bottles_02', 'potted_plant_01')
$textures = @('wood_floor_worn', 'worn_planks', 'wood_table_worn', 'white_planks_clean', 'stacked_stone_wall',
              'slab_tiles', 'brown_leather', 'knitted_fleece', 'rough_linen', 'fabric_pattern_07', 'snow_02')
$root = Join-Path $PSScriptRoot 'Assets/PolyHaven'
$headers = @{ 'User-Agent' = 'olli-vr-asset-fetch' }

function Get-File($url, $dest) {
    if (Test-Path $dest) { return }
    New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
    Invoke-WebRequest -Uri $url -OutFile $dest -Headers $headers
}

foreach ($id in $models) {
    $files = Invoke-RestMethod "https://api.polyhaven.com/files/$id" -Headers $headers
    $res = if ($files.fbx.'1k') { '1k' } else { ($files.fbx.PSObject.Properties | Select-Object -First 1).Name }
    $fbx = $files.fbx.$res.fbx
    $dir = Join-Path $root "Models/$id"
    Get-File $fbx.url (Join-Path $dir (Split-Path $fbx.url -Leaf))
    if ($fbx.include) { foreach ($p in $fbx.include.PSObject.Properties) { Get-File $p.Value.url (Join-Path $dir $p.Name) } }
    Write-Host "model   $id"
}
foreach ($id in $textures) {
    $files = Invoke-RestMethod "https://api.polyhaven.com/files/$id" -Headers $headers
    $dir = Join-Path $root "Textures/$id"
    foreach ($map in 'Diffuse', 'nor_gl', 'Rough') {
        $e = $files.$map.'1k'.jpg
        if ($e) { Get-File $e.url (Join-Path $dir (Split-Path $e.url -Leaf)) }
    }
    Write-Host "texture $id"
}
