def test_home_page_loads(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"Academic Course &amp; Schedule Planner" in response.data


def test_home_page_shows_planning_notice(client):
    response = client.get("/")

    assert b"not official registrations" in response.data
