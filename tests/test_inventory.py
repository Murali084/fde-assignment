def test_inventory_scenarios(api):
    n,m,Client=api
    if n != 2:
        import pytest; pytest.skip("Other activity")
    with Client(m.app) as c:
        base='/products'
        assert len(c.get(base).json())==3
        assert [r['product_name'] for r in c.get(base,params={'low_stock':True}).json()]==['Mouse']
        assert len(c.get(base,params={'low_stock':False}).json())==2
        body=dict(product_name='Webcam',category='Accessories',unit_price=2200,quantity=10,reorder_level=3)
        r=c.post(base,json=body); assert r.status_code==201
        url=base+'/'+r.json()['product_id']
        assert c.post(base,json={**body,'product_name':'WEBCAM'}).status_code==409
        assert c.post(base,json={**body,'quantity':-1}).status_code==422
        assert c.post(url+'/sell',json={'quantity':3}).json()['remaining_quantity']==7
        before=m.FILE_PATH.read_bytes()
        assert c.post(url+'/sell',json={'quantity':8}).status_code==409
        assert m.FILE_PATH.read_bytes()==before
        assert c.post(url+'/restock',json={'quantity':10}).json()['new_quantity']==17
        updated=dict(product_name='HD Webcam',category='Video',unit_price=2500,quantity=15,reorder_level=4)
        assert c.put(url,json=updated).json()=={'product_id':r.json()['product_id'],**updated}
        old=c.get(url).json()
        assert c.patch(url,json={'unit_price':2400}).json()=={**old,'unit_price':2400}
        assert c.delete(url).status_code==409
        assert c.post(url+'/sell',json={'quantity':15}).status_code==200
        assert c.delete(url).status_code==204
        assert c.get(url).status_code==404
