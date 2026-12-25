"""Request-scoped Alibaba Model Studio image-to-image adapter."""
import base64
import re
import json
import ssl
from urllib.request import Request, build_opener, ProxyHandler, HTTPSHandler, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from ai_image import ImageServiceError, _validate_key
from image_input import decode_image, encode_png

MODELS = {'qwen-image-3.0-pro', 'qwen-image-3.0', 'qwen-image-2.1-pro', 'qwen-image-2.1-turbo'}
REGIONS = {'cn-beijing': 'dashscope.aliyuncs.com', 'ap-southeast-1': 'dashscope-intl.aliyuncs.com',
           'us-east-1': 'dashscope-us.aliyuncs.com', 'cn-hongkong': 'cn-hongkong.dashscope.aliyuncs.com'}
SIZES = {'high': '2048x2048', 'medium': '1536x1536', 'low': '1024x1024'}
PROMPT = ('以原图为唯一造型参考，重绘适用于多色 FDM 打印的二维正视平面 Logo。严格保留文字、字形、比例、'
          '外轮廓、镂空及独立色块。去除金属反光、阴影、渐变、立体透视及纹理，统一真实固有色。'
          '边界平整光滑，无锯齿、杂点、缝隙；保留圆形、圆弧、直线、尖角和笔画。'
          '完整居中，保留原有白色区域和负空间，使用均匀纯白外部背景，不增添内容、水印或装饰。仅输出一张二维标志。')

def _settings(d):
    model, region, workspace = d.get('model'), d.get('region'), d.get('workspace', '')
    if not isinstance(model, str) or model not in MODELS or not isinstance(region, str) or region not in REGIONS:
        raise ImageServiceError('请选择支持的阿里云地域和图像模型。', 400, 'aliyun_settings')
    if not isinstance(workspace, str) or (workspace and not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}', workspace, re.I)):
        raise ImageServiceError('阿里云业务空间 ID 格式无效。', 400, 'aliyun_workspace')
    host = f'{workspace}.{region}.maas.aliyuncs.com' if workspace else REGIONS[region]
    return model, 'https://' + host

def _status(status):
    if status in (401, 403):
        raise ImageServiceError('阿里云认证失败或无权限，请检查 Key、地域和业务空间。', status, 'aliyun_auth')
    if status == 429:
        raise ImageServiceError('阿里云请求受限，请检查额度或稍后重试。', 429, 'aliyun_rate_limit')
    if status in (400, 404, 422):
        raise ImageServiceError('阿里云拒绝请求（HTTP %d），请检查模型开通情况、地域、业务空间及图片要求。' % status, 400, 'aliyun_request')
    if status != 200:
        raise ImageServiceError('阿里云服务响应异常（HTTP %d），未自动重试。' % status, 502, 'aliyun_upstream')

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def _request(method, url, key, payload=None, transport=None):
    headers = {'Authorization': 'Bearer ' + _validate_key(key), 'Accept': 'application/json'}
    try:
        if transport is not None:
            # Offline contract test seam. Live traffic uses the standard HTTPS library.
            import httpx
            with httpx.Client(transport=transport, follow_redirects=False, trust_env=False) as client:
                with client.stream(method,url,headers=headers,**({'json':payload} if payload is not None else {})) as response:
                    _status(response.status_code)
                    if payload is None:
                        return {}
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > 20_000_000:
                            raise ImageServiceError('阿里云图像响应超过大小限制。',502,'aliyun_image_invalid')
                    return json.loads(body)
        if payload is not None:
            headers['Content-Type'] = 'application/json'
        request = Request(url,headers=headers,data=json.dumps(payload,ensure_ascii=False).encode() if payload is not None else None,method=method)
        opener = build_opener(ProxyHandler({}), HTTPSHandler(context=ssl.create_default_context()), _NoRedirect())
        try:
            with opener.open(request,timeout=240 if payload is not None else 30) as response:
                _status(response.status)
                if payload is None:
                    return {}
                body = response.read(20_000_001)
                if len(body) > 20_000_000:
                    raise ImageServiceError('阿里云图像响应超过大小限制。',502,'aliyun_image_invalid')
                return json.loads(body)
        except HTTPError as exc:
            status = exc.code
            exc.close()
            _status(status)
    except ImageServiceError:
        raise
    except (TimeoutError, URLError, OSError):
        raise ImageServiceError('云端无法连接阿里云 HTTPS 服务或请求超时，请先检查本次任务状态。', 502, 'aliyun_network') from None
    except (ValueError, TypeError):
        raise ImageServiceError('阿里云返回格式无效。', 502, 'aliyun_response') from None
    except Exception:
        raise ImageServiceError('阿里云接口暂不可用，未自动重试。',502,'aliyun_upstream') from None

def check_connection(d, *, api_key, transport=None):
    model, origin = _settings(d)
    if d.get('region') != 'us-east-1' and not d.get('workspace'):
        raise ImageServiceError('检查连接需要填写阿里云业务空间 ID（生图可使用同地域的旧版共享接口）。', 400, 'aliyun_workspace_required')
    _request('GET', origin + '/api/v1/models', api_key, transport=transport)
    return {'ok': True, 'provider': 'aliyun', 'model': model, 'check': 'key_only'}

def redesign(d, *, api_key, transport=None):
    model, origin = _settings(d)
    size = SIZES.get(d.get('quality')) if isinstance(d.get('quality'), str) else None
    instructions = d.get('instructions', '')
    if not size or not isinstance(instructions, str) or len(instructions) > 2000:
        raise ImageServiceError('设计参数无效。', 400, 'aliyun_settings')
    value = d.get('image')
    source = decode_image(value, max_bytes=10*1024*1024)
    w,h = source.size
    if max(w,h) > 8000 or max(w,h) > min(w,h)*10:
        raise ImageServiceError('阿里云图片边长不得超过 8000 像素，长宽比不得超过 10:1。',400,'aliyun_dimensions')
    source.close()
    if not isinstance(value,str) or not re.fullmatch(r'data:image/(png|jpeg|jpg|webp);base64,[A-Za-z0-9+/]+={0,2}', value):
        raise ImageServiceError('阿里云仅接受 PNG、JPEG 或 WebP 图片。',400,'aliyun_image')
    payload = dict(model=model, image=value, prompt=PROMPT+(' 用户补充要求：'+instructions.strip() if instructions.strip() else ''),
                   size=size, n=1, response_format='b64_json', watermark=False, prompt_extend=False)
    result = _request('POST', origin+'/compatible-mode/v1/images/generations',api_key,payload,transport)
    try:
        raw = result['data'][0]['b64_json']
        image = decode_image(raw)
        png = encode_png(image)
        image.close()
        return {'image':'data:image/png;base64,'+base64.b64encode(png).decode('ascii'), 'model':model, 'provider':'aliyun'}
    except Exception:
        raise ImageServiceError('阿里云未返回有效图像，未进入建模。',502,'aliyun_image_invalid') from None
