$ErrorActionPreference='Stop'
New-Item -ItemType Directory -Force D:/Qwen535|Out-Null
foreach($k in 'GPTQ-Int4','AWQ'){
 $name="Qwen/Qwen2.5-0.5B-Instruct-$k"
 curl.exe -fsSL --retry 2 "https://huggingface.co/api/models/${name}?blobs=true" -o "$k.json"
 $m=Get-Content "$k.json" -Raw|ConvertFrom-Json
 $w=$m.siblings|Where-Object rfilename -like '*.safetensors'
 $w|Select-Object rfilename,size
 $url="https://huggingface.co/$name/resolve/"+$m.sha
 curl.exe -fsSL "$url/config.json" -o "$k.config.json"
 $file="D:/Qwen535/$k.safetensors"
 curl.exe -fsSL --retry 3 "$url/$($w.rfilename)" -o $file
 if($LASTEXITCODE -or (Get-FileHash $file).Hash -ne $w.lfs.sha256){throw "$k hash"}
 "PASS $k"
}
