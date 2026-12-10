def test_enrollment_scenarios(api):
    n,m,Client = api
    if n != 1:
        import pytest; pytest.skip("Other activity")
    with Client(m.app) as c:
        base='/enrollments'
        assert len(c.get(base).json()) == 3
        body=dict(student_name='Divya',email='divya@example.com',course='FastAPI',fee_paid=5000)
        r=c.post(base,json=body); assert r.status_code==201
        url=base+'/'+r.json()['enrollment_id']
        assert c.get(base,params={'course':'FastAPI','status':'Active'}).json()==[r.json()]
        before=m.FILE_PATH.read_bytes()
        assert c.post(base,json={**body,'email':'DIVYA@example.com'}).status_code==409
        assert c.post(base,json={**body,'email':'other@example.com','fee_paid':10001}).status_code==422
        assert c.patch(url,json={'status':'Completed'}).status_code==422
        assert m.FILE_PATH.read_bytes()==before
        updated=dict(student_name='Divya R',email='new@example.com',course='Python',fee_paid=6000,status='Active')
        assert c.put(url,json=updated).json()=={'enrollment_id':r.json()['enrollment_id'],**updated}
        old=c.get(url).json()
        assert c.patch(url,json={'fee_paid':12000}).json()=={**old,'fee_paid':12000}
        assert c.patch(url,json={'status':'Cancelled'}).status_code==200
        assert c.patch(url,json={'status':'Active'}).status_code==409
        assert c.delete(url).status_code==204
        assert c.get(url).status_code==404
        assert c.post(base,json=body).json()['enrollment_id'] != r.json()['enrollment_id']
