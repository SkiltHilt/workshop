import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  vus: 10,
  duration: "45s",
};

export default function () {
  const response = http.get("http://localhost:8000/");
  check(response, {
    "status is 200": (r) => r.status === 200,
  });
  sleep(0.1);
}
