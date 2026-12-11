export type EventStatus = "Upcoming" | "Ongoing" | "Ended";

export type EventItem = {
  id: number;
  title: string;
  description: string;
  category: string;
  date: string;
  time: string;
  wilaya: string;
  commune: string;
  location: string;
  organizer: string;
  status: EventStatus;
};
