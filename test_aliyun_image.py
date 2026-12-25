import base64
import io
import json
import unittest
import httpx
from PIL import Image
from ai_image import ImageServiceError
from aliyun_image import check_connection, redesign

b = io.BytesIO()
Image.new('RGB', (16,16), 'red').save(b,format='PNG')
PNG = base64.b64encode(b.getvalue()).decode()
INPUT = {'model':'qwen-image-3.0-pro','region':'cn-beijing','workspace':'ws-test',
         'image':'data:image/png;base64,'+PNG,'quality':'high','instructions':'保留文字'}

class AlibabaTest(unittest.TestCase):
    def test_contract(self):
        requests = []
        def mock(req):
            requests.append(req)
            self.assertEqual(req.headers['authorization'],'Bearer dummy-key')
            self.assertEqual(req.url.host,'ws-test.cn-beijing.maas.aliyuncs.com')
            if req.method=='GET':
                self.assertEqual(req.url.path,'/api/v1/models')
                return httpx.Response(200,json={'success':True})
            self.assertEqual(req.url.path,'/compatible-mode/v1/images/generations')
            d = json.loads(req.content)
            self.assertEqual(d['image'], INPUT['image'])
            self.assertEqual(d['model'], INPUT['model'])
            self.assertEqual(d['size'],'2048x2048')
            self.assertEqual(d['response_format'],'b64_json')
            self.assertFalse(d['watermark'])
            return httpx.Response(200,json={'data':[{'b64_json':PNG}]})
        transport=httpx.MockTransport(mock)
        self.assertTrue(check_connection(INPUT,api_key='dummy-key',transport=transport)['ok'])
        self.assertTrue(redesign(INPUT,api_key='dummy-key',transport=transport)['image'].startswith('data:image/png;base64,'))
        self.assertEqual(len(requests),2)
    def test_bad_parameters(self):
        for value in ({'workspace':'bad.example/'},{'region':'evil.example'},{'model':'other'},{'image':'https://example.com/image'},{'quality':'unknown'}):
            with self.assertRaises((ImageServiceError, ValueError)):
                redesign({**INPUT,**value},api_key='dummy-key',transport=httpx.MockTransport(lambda r:self.fail('unexpected request')))
        with self.assertRaises(ImageServiceError):
            check_connection({**INPUT,'workspace':''},api_key='dummy-key')
    def test_errors(self):
        for code,expected in ((401,401),(403,403),(429,429),(302,502),(500,502)):
            transport=httpx.MockTransport(lambda req:httpx.Response(code,json={'secret':'dummy-key'}))
            with self.assertRaises(ImageServiceError) as cm:
                check_connection(INPUT,api_key='dummy-key',transport=transport)
            self.assertEqual(cm.exception.status,expected)
            self.assertNotIn('dummy-key',str(cm.exception))
        with self.assertRaises(ImageServiceError):
            redesign(INPUT,api_key='dummy-key',transport=httpx.MockTransport(lambda req:httpx.Response(200,json={'data':[{'b64_json':'invalid'}]})))
if __name__=='__main__':
    unittest.main()
