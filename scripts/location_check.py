from app.db import close_pool, fetch_all


def main() -> None:
    print("india-ish locations:")
    for row in fetch_all(
        """
        select coalesce(location,'(none)') as loc, count(*) as n
        from jobs
        where location ilike '%india%' or location ilike '%bengaluru%'
           or location ilike '%bangalore%' or location ilike '%hyderabad%'
           or location ilike '%pune%' or location ilike '%chennai%'
           or location ilike '%mumbai%' or location ilike '%gurgaon%'
           or location ilike '%noida%'
        group by 1 order by n desc limit 25
        """
    ):
        print(row)
    print("\ncountry labels:")
    for row in fetch_all("select coalesce(country,'NULL') c, count(*) n from jobs group by 1 order by n desc"):
        print(row)
    print("\nearly-career by country:")
    for row in fetch_all(
        "select coalesce(country,'NULL') c, count(*) n from jobs "
        "where seniority in ('intern','entry') group by 1 order by n desc"
    ):
        print(row)
    close_pool()


if __name__ == "__main__":
    main()
