def test_common(api):
    n,m,Client=api
    base='/enrollments' if n==1 else '/products'
    body= dict(student_name='Test',email='test@example.com',course='Python',fee_paid=100) if n==1 else dict(product_name='Test',category='Test',unit_price=10,quantity=0,reorder_level=0)
    with Client(m.app) as c:
        assert c.get('/docs').status_code==200
        assert c.get(base+'/unknown').status_code==404
        assert c.post(base,json={}).status_code==422
        r=c.post(base,json=body); assert r.status_code==201
        url=base+'/'+r.json()[m.ID]
    with Client(m.app) as c:
        assert c.get(url).json()==r.json()
        for row in c.get(base).json():
            path=base+'/'+row[m.ID]
            if n==2: assert c.patch(path,json={'quantity':0}).status_code==200
            assert c.delete(path).status_code==204
        assert c.get(base).json()==[]
        assert m.FILE_PATH.read_text().splitlines()==[','.join(m.HEADERS)]
    m.FILE_PATH.unlink()
    with Client(m.app) as c:
        assert c.get(base).json()==[]
        assert m.FILE_PATH.read_text().splitlines()==[','.join(m.HEADERS)]
