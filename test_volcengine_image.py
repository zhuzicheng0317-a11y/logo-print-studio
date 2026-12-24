import unittest, json, base64, io
import httpx
from PIL import Image
from volcengine_image import redesign, check_connection, VISION_MODEL, IMAGE_MODEL, FIELDS
from ai_image import ImageServiceError
from image_input import ImageInputError

def sample():
    f=io.BytesIO(); Image.new('RGB',(37,23),'red').save(f,'PNG')
    return base64.b64encode(f.getvalue()).decode()

class ArkTest(unittest.TestCase):
    def setUp(self):
        self.calls=[]
        self.vision={'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':json.dumps({k:'样本视觉描述' for k in FIELDS})}]}]}
        self.image={'data':[{'b64_json':sample()}]}
        self.models={'data':[{'id':VISION_MODEL},{'id':IMAGE_MODEL}]}
        self.code=200
        self.payload={'model':IMAGE_MODEL,'image':'data:image/png;base64,'+sample(),'quality':'high','instructions':'保留文字'}
        self.transport=httpx.MockTransport(self.handler)

    def handler(self, request):
        self.calls.append(request)
        assert request.headers['Authorization']=='Bearer fake-ark-test'
        assert request.url.host=='ark.cn-beijing.volces.com'
        if request.url.path.endswith('/responses'):
            return httpx.Response(self.code,json=self.vision)
        if request.url.path.endswith('/images/generations'):
            return httpx.Response(200,json=self.image)
        return httpx.Response(200,json=self.models)

    def run_design(self):
        return redesign(self.payload,api_key='fake-ark-test',transport=self.transport)

    def test_two_stage(self):
        result=self.run_design()
        self.assertEqual(len(self.calls),2)
        first,second=map(lambda request:json.loads(request.content),self.calls)
        self.assertEqual(first['model'],VISION_MODEL)
        self.assertEqual(second['model'],IMAGE_MODEL)
        self.assertEqual(first['input'][0]['content'][0]['image_url'],second['image'])
        self.assertEqual(second['size'],'2K')
        self.assertIn('样本视觉描述',second['prompt'])
        self.assertTrue(result['image'].startswith('data:image/png;base64,'))
        self.assertNotIn('fake-ark-test',str(result))
        self.assertEqual(result['vision_model'],VISION_MODEL)

    def test_vision_invalid(self):
        self.vision={'output':[]}
        with self.assertRaises(ImageServiceError):self.run_design()
        self.assertEqual(len(self.calls),1)

    def test_vision_auth(self):
        self.code=403
        with self.assertRaises(ImageServiceError) as e:self.run_design()
        self.assertEqual(e.exception.status,403)
        self.assertEqual(len(self.calls),1)

    def test_image_invalid(self):
        self.image={'data':[{'b64_json':'INVALID'}]}
        with self.assertRaises(ImageServiceError):self.run_design()
        self.assertEqual(len(self.calls),2)

    def test_key_and_model(self):
        with self.assertRaises(ImageServiceError):redesign(self.payload,api_key='\n',transport=self.transport)
        self.payload['model']='wrong'
        with self.assertRaises(ImageServiceError):self.run_design()
        self.assertEqual(len(self.calls),0)

    def test_input_invalid(self):
        self.payload['image']='bad'
        with self.assertRaises(ImageInputError):self.run_design()
        self.assertEqual(len(self.calls),0)

    def test_connection(self):
        result=check_connection(self.payload,api_key='fake-ark-test',transport=self.transport)
        self.assertEqual(result['check'],'model_listing_only')
        self.models={'data':[{'id':VISION_MODEL}]}
        with self.assertRaises(ImageServiceError):check_connection(self.payload,api_key='fake-ark-test',transport=self.transport)
        self.assertTrue(all(c.method=='GET' for c in self.calls))


class ArkHttpTest(unittest.TestCase):
    def test_routes_and_key_scope(self):
        import threading, http.client, uuid
        from unittest.mock import patch
        from studio_server import create_server
        server=create_server(port=0,token='fake-studio-token')
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        port=server.server_address[1]
        def request(path, headers, payload=None):
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
            h={'Content-Type':'application/json','Authorization':'Bearer fake-studio-token',
               'X-Studio-Session':str(uuid.uuid4()),'Origin':f'http://127.0.0.1:{port}',**headers}
            try:
                conn.request('GET' if payload is None else 'POST',path,headers=h,body=None if payload is None else json.dumps(payload))
                r=conn.getresponse();return r.status,json.loads(r.read())
            finally:conn.close()
        try:
            status,config=request('/api/config',{})
            self.assertEqual(status,200);self.assertIn('volcengine',config['providers'])
            with patch('volcengine_image.redesign', return_value={'provider':'volcengine','image':'data:image/png;base64,'+sample()}) as fn:
                status,result=request('/ai/volcengine/redesign',{'X-Ark-Key':'fake-ark'},{'model':IMAGE_MODEL})
                self.assertEqual(status,200);self.assertEqual(fn.call_args.kwargs['api_key'],'fake-ark')
                for path,h in [('/ai/volcengine/redesign',{'X-Ark-Key':'fake','X-OpenAI-Key':'fake'}),('/ai/redesign',{'X-Ark-Key':'fake'}),('/recognize',{'X-Ark-Key':'fake'}),('/generate',{'X-Ark-Key':'fake'})]:
                    status,_=request(path,h,{})
                    self.assertEqual(status,400)
                self.assertEqual(fn.call_count,1)
        finally:server.shutdown();server.server_close();thread.join(timeout=3)
if __name__=='__main__':unittest.main()
